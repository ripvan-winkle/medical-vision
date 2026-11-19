"""Personal, local questions anchored to one immutable knowledge entry."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .followups import context
from .identity import current, require_origin
from .knowledge import KnowledgeError, load_entry
from .knowledge_library import (
    ALIASES,
    current_entries,
    normalized,
    public_entry,
    resolve_entry,
)
from .knowledge_retrieval import SOURCES, retrieve_by_label
from .review_drafts import canonical, digest, is_current_run, owned_record
from .run_contract import LABELS

router = APIRouter(prefix="/api/knowledge-questions")


class OpenConversation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    knowledge_id: str
    version: str = Field(pattern=r"^[0-9a-f]{64}$")
    run_id: uuid.UUID | None = None
    body_key: str | None = None
    catalog_sha: str | None = None


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=500)

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, value):
        return value.strip() if isinstance(value, str) else value


class Retry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attempt: int = Field(ge=1)


def drawer_entry(reference, display_version, catalog_sha):
    if reference not in SOURCES:
        raise HTTPException(404, "知识概念不存在")
    kid, url, license_name, license_url = SOURCES[reference]
    label = LABELS[int(reference[1:]) - 1]
    if catalog_sha:
        found = retrieve_by_label(label)
        if found["status"] == "read_failed":
            raise HTTPException(503, "知识读取失败")
        if not found["entries"]:
            raise HTTPException(404, "知识概念不存在")
        if found["catalog_sha256"] != catalog_sha:
            raise HTTPException(409, "知识版本已变化")
        entry = {**found["entries"][0], "corpus_version": found["corpus_version"]}
        visible = {
            "reference": reference,
            "label": entry["label"],
            "limitation": entry["limitation"],
            "concept": entry["concept"]["text"],
            "excerpt": entry["excerpt"]["text"],
            **entry["source"],
        }
    else:
        try:
            visible = {"reference": reference, **load_entry(reference)}
        except KnowledgeError as exc:
            raise HTTPException(503, "知识读取失败") from exc
        if visible["label"] != label or visible["url"] != url:
            raise HTTPException(409, "知识条目与已登记来源不一致")
        entry = {
            "knowledge_id": kid,
            "label": label,
            "concept": {"text": visible["concept"]},
            "excerpt": {"text": visible["excerpt"]},
            "limitation": visible["limitation"],
            "source": {
                k: visible[k]
                for k in ("title", "organization", "version", "location", "url")
            },
            "license": {"name": license_name, "url": license_url},
            "corpus_version": "vision-direct-catalog",
        }
    if digest(visible) != display_version:
        raise HTTPException(409, "知识版本已变化")
    return public_entry(entry)


def local_answer(question, entry):
    query = normalized(question)
    if any(
        word in query
        for word in (
            "本图",
            "本张",
            "这张",
            "分数",
            "侧别",
            "病灶",
            "左侧",
            "右侧",
            "确诊",
            "诊断",
            "用药",
            "治疗",
            "患病概率",
        )
    ):
        return "no_basis", None
    terms = {
        normalized(entry["label"]),
        *ALIASES.get(entry["knowledge_id"], "").split(),
    }
    if any(
        label in query
        and label not in terms
        and not any(label in term for term in terms)
        for label in LABELS
    ):
        return "no_match", None
    if any(word in query for word in ("原文", "出处", "来源", "引用", "版本")) and (
        any(term in query for term in terms)
        or any(word in query for word in ("这个", "这条", "上述", "定义", "原文在哪"))
    ):
        source = entry["source"]
        return (
            "succeeded",
            f"{entry['label']}的原文见{source['organization']}《{source['title']}》{source['location']}。打开引用可核对原文和版本。",
        )
    if (
        any(term in query for term in terms)
        or any(word in query for word in ("这个概念", "这个定义", "该概念"))
    ) and any(
        word in query
        for word in ("意思", "什么", "定义", "概念", "含义", "解释", "介绍")
    ):
        return "succeeded", entry["concept"]["text"] + " " + entry["limitation"]
    if any(
        word in query for word in ("适用范围", "有什么限制", "有哪些限制", "能说明什么")
    ):
        return "succeeded", entry["limitation"]
    return "no_match", None


def conversation(conn, owner, session_id, run_id, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    row = (
        conn.execute(
            text(
                """
        SELECT * FROM vision_knowledge_conversations
        WHERE id=:id AND owner_id=:owner AND run_id IS NOT DISTINCT FROM CAST(:run AS uuid)
    """
                + suffix
            ),
            {"id": session_id, "owner": owner, "run": run_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "知识会话不存在或无权访问")
    return row


def validate_study(conn, row, owner):
    if (
        row["run_id"]
        and context(conn, row["run_id"], owner, "machine")["key"] != row["body_key"]
    ):
        raise HTTPException(409, "原研究正文已变化，请重新打开概念")


def turn_view(row):
    return {
        key: row[key]
        for key in ("id", "question", "status", "answer", "attempt", "operation_id")
    }


@router.get("/concepts")
def concepts(request: Request):
    current(request)
    try:
        with request.app.state.engine.connect() as conn:
            entries = current_entries(conn)
            return {
                "items": [public_entry(entries[k]) for k in ALIASES if k in entries]
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "常用概念读取失败") from exc


@router.get("/conversations")
def history(request: Request, offset: int = Query(default=0, ge=0, le=10000)):
    owner = current(request)["id"]
    try:
        with request.app.state.engine.connect() as conn:
            rows = (
                conn.execute(
                    text("""
                SELECT c.id,c.run_id,c.entry->>'label' AS label,c.knowledge_id,c.updated_at,
                       c.entry->'source'->>'version' AS source_version, recent.question AS latest_question
                FROM vision_knowledge_conversations c
                JOIN LATERAL (
                    SELECT question FROM vision_knowledge_turns t WHERE t.conversation_id=c.id
                    ORDER BY t.created_at DESC,t.id DESC LIMIT 1
                ) recent ON true
                WHERE c.owner_id=:owner
                ORDER BY c.updated_at DESC,c.id OFFSET :offset LIMIT 21
            """),
                    {"owner": owner, "offset": offset},
                )
                .mappings()
                .all()
            )
            return {
                "items": [dict(row) for row in rows[:20]],
                "next_offset": offset + 20 if len(rows) > 20 else None,
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "知识问答历史读取失败") from exc


@router.post("/conversations")
def open_conversation(body: OpenConversation, request: Request):
    require_origin(request)
    owner = current(request)["id"]
    try:
        with request.app.state.engine.begin() as conn:
            if body.run_id:
                scope = context(conn, body.run_id, owner, "machine")
                if body.body_key != scope["key"]:
                    raise HTTPException(409, "原研究正文已变化")
                entry = drawer_entry(body.knowledge_id, body.version, body.catalog_sha)
                scope_key = f"{body.run_id}:{body.body_key}"
            else:
                if body.body_key or body.catalog_sha:
                    raise HTTPException(422, "独立问答不使用研究正文")
                entry = resolve_entry(conn, owner, body.knowledge_id, body.version)
                scope_key = "library"
            params = {
                "id": uuid.uuid4(),
                "owner": owner,
                "run": body.run_id,
                "body": body.body_key,
                "scope": scope_key,
                "kid": entry["knowledge_id"],
                "version": entry["version"],
                "entry": canonical(entry),
            }
            conn.execute(
                text("""
                INSERT INTO vision_knowledge_conversations(id,owner_id,run_id,body_key,scope_key,knowledge_id,entry_version,entry)
                VALUES (:id,:owner,:run,:body,:scope,:kid,:version,CAST(:entry AS jsonb))
                ON CONFLICT(owner_id,scope_key,knowledge_id,entry_version) DO NOTHING
            """),
                params,
            )
            identifier = conn.execute(
                text("""
                SELECT id FROM vision_knowledge_conversations
                WHERE owner_id=:owner AND scope_key=:scope AND knowledge_id=:kid AND entry_version=:version
            """),
                params,
            ).scalar_one()
            return {"id": identifier}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "知识会话暂不可用") from exc


@router.get("/conversations/{session_id}")
def read_conversation(
    session_id: uuid.UUID, request: Request, run_id: uuid.UUID | None = None
):
    owner = current(request)["id"]
    try:
        with request.app.state.engine.begin() as conn:
            row = conversation(conn, owner, session_id, run_id)
            conn.execute(
                text("""
                UPDATE vision_knowledge_turns SET status='failed',updated_at=clock_timestamp()
                WHERE conversation_id=:id AND status='pending' AND updated_at < now()-interval '30 seconds'
            """),
                {"id": session_id},
            )
            turns = (
                conn.execute(
                    text("""
                SELECT * FROM vision_knowledge_turns WHERE conversation_id=:id ORDER BY created_at,id
            """),
                    {"id": session_id},
                )
                .mappings()
                .all()
            )
            return {
                "id": row["id"],
                "run_id": row["run_id"],
                "body_key": row["body_key"],
                "entry": row["entry"],
                "turns": [turn_view(turn) for turn in turns],
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "会话读取失败") from exc


def complete(engine, identifier, attempt, question, entry, answerer):
    try:
        status, answer = answerer(question, entry)
        if (
            status not in {"succeeded", "no_match", "no_basis"}
            or (
                status == "succeeded"
                and (not isinstance(answer, str) or not answer.strip())
            )
            or (status != "succeeded" and answer is not None)
        ):
            raise ValueError("invalid local answer")
    except Exception:  # noqa: BLE001 - retain question without exposing private text in logs
        status, answer = "failed", None
    try:
        with engine.begin() as conn:
            conn.execute(
                text("""
                UPDATE vision_knowledge_turns SET status=:status,answer=:answer,updated_at=clock_timestamp()
                WHERE id=:id AND attempt=:attempt AND status='pending'
            """),
                {
                    "id": identifier,
                    "attempt": attempt,
                    "status": status,
                    "answer": answer,
                },
            )
    except SQLAlchemyError:
        pass  # The read path expires a stranded pending attempt.


def enqueue(
    session_id,
    request,
    background,
    run_id,
    *,
    question=None,
    operation=None,
    retry=None,
    turn_id=None,
):
    require_origin(request)
    owner = current(request)["id"]
    engine = request.app.state.engine
    try:
        with engine.begin() as conn:
            session = conversation(conn, owner, session_id, run_id, lock=True)
            validate_study(conn, session, owner)
            if retry is None:
                existing = (
                    conn.execute(
                        text("""
                    SELECT * FROM vision_knowledge_turns WHERE conversation_id=:session AND operation_id=:operation
                """),
                        {"session": session_id, "operation": operation},
                    )
                    .mappings()
                    .one_or_none()
                )
                if existing:
                    if existing["question"] != question:
                        raise HTTPException(409, "操作已用于另一问题")
                    return turn_view(existing)
                if conn.execute(
                    text(
                        "SELECT 1 FROM vision_knowledge_turns WHERE conversation_id=:session AND status='pending'"
                    ),
                    {"session": session_id},
                ).first():
                    raise HTTPException(409, "已有问题等待回答")
                row = (
                    conn.execute(
                        text("""
                    INSERT INTO vision_knowledge_turns(id,conversation_id,operation_id,question,status)
                    VALUES (:id,:session,:operation,:question,'pending') RETURNING *
                """),
                        {
                            "id": uuid.uuid4(),
                            "session": session_id,
                            "operation": operation,
                            "question": question,
                        },
                    )
                    .mappings()
                    .one()
                )
            else:
                existing = (
                    conn.execute(
                        text(
                            "SELECT * FROM vision_knowledge_turns WHERE id=:id AND conversation_id=:session"
                        ),
                        {"id": turn_id, "session": session_id},
                    )
                    .mappings()
                    .one_or_none()
                )
                if not existing:
                    raise HTTPException(404, "问题不存在")
                if existing["status"] != "failed" or existing["attempt"] != retry:
                    return turn_view(existing)
                if conn.execute(
                    text(
                        "SELECT 1 FROM vision_knowledge_turns WHERE conversation_id=:session AND status='pending'"
                    ),
                    {"session": session_id},
                ).first():
                    raise HTTPException(409, "已有问题等待回答")
                row = (
                    conn.execute(
                        text("""
                    UPDATE vision_knowledge_turns SET status='pending',attempt=attempt+1,updated_at=clock_timestamp()
                    WHERE id=:id RETURNING *
                """),
                        {"id": turn_id},
                    )
                    .mappings()
                    .one()
                )
            conn.execute(
                text(
                    "UPDATE vision_knowledge_conversations SET updated_at=clock_timestamp() WHERE id=:id"
                ),
                {"id": session_id},
            )
        background.add_task(
            complete,
            engine,
            row["id"],
            row["attempt"],
            row["question"],
            session["entry"],
            getattr(request.app.state, "knowledge_answerer", local_answer),
        )
        return turn_view(row)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "知识问题暂未确认") from exc


@router.post("/conversations/{session_id}/turns", status_code=202)
def ask(
    session_id: uuid.UUID,
    body: Question,
    request: Request,
    background: BackgroundTasks,
    operation: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
    run_id: uuid.UUID | None = None,
):
    return enqueue(
        session_id,
        request,
        background,
        run_id,
        question=body.question,
        operation=operation,
    )


@router.post("/conversations/{session_id}/turns/{turn_id}/retry", status_code=202)
def retry_turn(
    session_id: uuid.UUID,
    turn_id: uuid.UUID,
    body: Retry,
    request: Request,
    background: BackgroundTasks,
    run_id: uuid.UUID | None = None,
):
    return enqueue(
        session_id, request, background, run_id, retry=body.attempt, turn_id=turn_id
    )


def summary_answer(
    conn, owner, run_id, scope, turn_id, source_kind: Literal["study", "library"]
):
    row = (
        conn.execute(
            text("""
        SELECT t.answer,c.run_id,c.body_key,c.entry FROM vision_knowledge_turns t
        JOIN vision_knowledge_conversations c ON c.id=t.conversation_id
        WHERE t.id=:turn AND c.owner_id=:owner AND t.status='succeeded'
    """),
            {"turn": turn_id, "owner": owner},
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise HTTPException(404, "有据的本人回答不存在")
    if source_kind == "study" and (
        row["run_id"] != run_id or row["body_key"] != scope["key"]
    ):
        raise HTTPException(404, "回答不属于当前研究正文")
    if source_kind == "library" and row["run_id"] is not None:
        raise HTTPException(404, "回答不属于独立知识库")
    if not is_current_run(conn, run_id, owned_record(conn, run_id, owner), owner):
        raise HTTPException(409, "请在记录的当前运行添加摘要")
    entry = row["entry"]
    ref = entry["knowledge_id"]
    return {
        "kind": "answer",
        "run_id": str(run_id),
        "body_key": scope["key"],
        "body_label": scope["label"],
        "turn_id": str(turn_id),
        "text": row["answer"],
        "references": [ref],
        "evidence": [],
        "knowledge_refs": [
            {
                "reference": ref,
                "corpus_version": entry["corpus_version"],
                "catalog_sha256": entry["version"],
                "entry": entry,
            }
        ],
    }
