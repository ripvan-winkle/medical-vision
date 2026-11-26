"""Local, owner-scoped evidence follow-ups with durable operation identities."""

import asyncio
import hashlib
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from anyio import to_thread
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from . import draft_followup_bases, vision_knowledge
from .comparison_followups import answer_comparison, comparison_references
from .cursors import decode_cursor, encode_cursor
from .daily_knowledge_access import (
    daily_binding_readable,
    dependencies_readable,
    source_readable,
    turn_readable,
)
from .followup_intent import LATERALITY_QUERY, mass_size_requested, size_intent
from .followup_knowledge import (
    FOLLOWUP_KNOWLEDGE_IDS,
    answer_question,
    local_clinical_question,
    requests_concept,
)
from .followup_quotes import Quote, body_label, freeze_quotes, public_quotes, scope_base
from .followup_stream import event, read_slot, subscribe
from .identity import COOKIE, current, require_origin
from .identity import digest as session_digest
from .image_routes import approved_sample_bytes, sample_catalog
from .invited_learning import ProductionAccess
from .knowledge_retrieval import retrieve_by_label
from .public_learning import (
    PUBLIC_TOPIC_ALIASES,
    canonical_learning,
    complete_public_question,
    effusion_location_question,
    private_or_case_question,
    public_context_required,
    public_image_score_question,
    source_followup_question,
)
from .research_generation import (
    FIVE_LABEL_CONTRACT,
    Mode,
    active_generation_session,
    five_label_payload,
    followup_payload,
    generated_followup,
    ordered_references,
    wire_evidence,
)
from .review_drafts import owned_base, owned_record
from .revisions import source_snapshot
from .run_contract import evidence_items
from .sample_followups import (
    answer_annotation_question,
    answer_sample_question,
    sample_for_body,
    sample_questions,
)
from .sample_provenance import REGISTERED_SAMPLE_HASHES

router = APIRouter(prefix="/api")


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base: str
    body_key: str | None = None
    question: str = Field(max_length=500)
    reference: Literal["E1", "E2", "E3", "E4", "E5"] | None = None
    quotes: list[Quote] = Field(default_factory=list, max_length=5)
    mode: Mode = "local"
    generation_contract: Literal["five-label-v1"] | None = None
    parent_operation_id: uuid.UUID | None = None

    @field_validator("question", mode="before")
    @classmethod
    def clean(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("empty")
        return value.strip()


class RetryBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base: str
    body_key: str | None = None


def context(conn, run_id, owner, base, *, lock_rows=True):
    if not lock_rows and base != "machine":
        raise ValueError("Unfenced context is only available for machine observation")
    record = owned_record(conn, run_id, owner, lock_rows=lock_rows)
    extra = {}
    if base.startswith("draft:"):
        extra = draft_followup_bases.resolve(conn, run_id, owner, record, base)
        snapshot = extra["source_snapshot"]
        body_key, label = extra["key"], extra["label"]
    elif base == "machine":
        _, digest = owned_base(conn, run_id, owner, lock_rows=lock_rows)
        snapshot = source_snapshot(conn, run_id)
        body_key = "machine:" + digest
        label = "机器原稿"
        explanation = snapshot.get("explanation") or {}
        extra["body_texts"] = {
            item["reference"]: item["text"] for item in explanation.get("items") or []
            if isinstance(item, dict) and isinstance(item.get("reference"), str) and isinstance(item.get("text"), str)
        }
    else:
        try:
            revision = uuid.UUID(base)
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, "正文身份无效") from exc
        row = (
            conn.execute(
                text(
                    "SELECT id,number,content,content_digest,source_digest,source_snapshot FROM vision_revisions WHERE id=:id AND run_id=:run AND owner_id=:owner"
                ),
                {"id": revision, "run": run_id, "owner": owner},
            )
            .mappings()
            .first()
        )
        if row is None:
            raise HTTPException(404, "版本不存在或无权访问")
        snapshot = row["source_snapshot"]
        body_key = (
            f"revision:{row['id']}:{row['content_digest']}:{row['source_digest']}"
        )
        label = f"已保存版本 v{row['number']}"
        extra["body_texts"] = {
            ref: item["text"] for ref, item in ((row.get("content") or {}).get("items") or {}).items()
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        }
    try:
        evidence = snapshot["evidence"]
        if evidence != evidence_items([item["score"] for item in evidence]):
            raise TypeError
        model = snapshot.get("model_version") or "未提供"
        if not isinstance(model, str):
            raise TypeError
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(409, "证据快照不可用") from exc
    return {**extra, "key": body_key, "label": label, "evidence": evidence, "model": model, "source_snapshot": snapshot}



def source_bundle(scope, reference):
    """Read only the selected body's evidence, never another Run or latest revision."""
    item = next((x for x in scope["evidence"] if x["reference"] == reference), None)
    if item is None:
        raise HTTPException(404, "证据项不存在")
    sample = sample_for_body(scope)
    return {
        "body_key": scope["key"],
        "label": scope["label"],
        "reference": reference,
        "evidence": {**item, "model_version": scope["model"]},
        "image_scores": scope["evidence"],
        "sample": {"status": "matched" if sample else "unavailable", "data": sample},
        "knowledge": retrieve_by_label(item["label"]),
    }


@router.get("/research-runs/{run_id}/followup-sources/{reference}")
def read_sources(
    run_id: uuid.UUID, reference: str, request: Request,
    base: str = "machine", body_key: str = "",
):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            scope = context(conn, run_id, user["id"], base)
        if body_key != scope["key"]:
            raise HTTPException(409, "正文身份已变化，请重新读取会话")
        return {"run_id": str(run_id), "base": base, **source_bundle(scope, reference)}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "依据暂不可用") from exc


def lock(conn, owner, run_id, key):
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": f"followup:{owner}:{run_id}:{key}"},
    )


def expire_pending(conn, owner, run_id, key):
    conn.execute(
        text(
            "UPDATE vision_followup_turns SET status='failed',error_code='interrupted',finished_at=now() WHERE owner_id=:owner AND run_id=:run AND body_key=:key AND status='pending' AND created_at < now()-interval '30 seconds' AND NOT COALESCE((generation->'vision_knowledge'->>'dispatched')::boolean,false)"
        ),
        {"owner": owner, "run": run_id, "key": key},
    )


def view_turn(row):
    generation = row.get("generation") or {}
    answer = row["answer"]
    binding = generation.get(vision_knowledge.MARKER)
    awaiting_receipt = (
        row["status"] == "pending" and binding and binding["dispatched"]
        and (binding.get("uncertain") or binding.get("receipt_accepted")
             or row["created_at"] < datetime.now(UTC) - timedelta(seconds=30))
    )
    five_label = generation.get("contract") == FIVE_LABEL_CONTRACT
    if five_label and isinstance(answer, dict):
        answer = {**answer, "literature": [
            {key: value for key, value in item.items() if key != "excerpt"}
            for item in answer.get("literature", [])
        ]}
    return {
        "id": str(row["id"]),
        "operation_id": str(row["operation_id"]),
        "question": row["question"],
        "status": "awaiting_receipt" if awaiting_receipt else row["status"],
        **({
            "vision_knowledge": True,
            "knowledge_source": (generation.get("receipt") or {}).get("retrieval_source"),
            **({"receipt_recheck_at": binding["receipt_recheck_at"]}
               if awaiting_receipt and binding.get("receipt_recheck_at") else {}),
            **({"receipt_unconfirmed": True}
               if awaiting_receipt and "receipt_recheck_at" in binding and binding["receipt_recheck_at"] is None else {}),
            **({"can_recover_receipt": True} if vision_knowledge.recoverable_threshold(row, binding) else {}),
            **({"receipt_recovery": generation["receipt_recovery"]} if generation.get("receipt_recovery") else {}),
        } if binding else {}),
        "answer": answer,
        **({"previous_source_turn": generation["previous_source_turn"]} if generation.get("previous_source_turn") else {}),
        **({"generation_contract": FIVE_LABEL_CONTRACT} if five_label else {}),
        **({"local_fallback": generation["local_fallback"]} if answer and generation.get("local_fallback") else {}),
        "error_code": row["error_code"],
        "created_at": row["created_at"].isoformat(),
        "quotes": public_quotes(row.get("quotes") or []),
        **({
            "requested_mode": row["requested_mode"],
            "executed_mode": (row.get("generation") or {}).get("executed_mode"),
            "generation_origin": (row.get("generation") or {}).get("origin"),
        } if row.get("requested_mode") not in (None, "local") else {}),
        **({"retry_of": str(row["retry_of"])} if row.get("retry_of") else {}),
    }


def generate(
    engine,
    turn_id,
    owner,
    run_id,
    base,
    body_key,
    session_hash,
    snapshot,
    previous,
    question,
    executor,
):
    try:
        sample = sample_for_body(snapshot)
        sample_answer = answer_sample_question(question, snapshot, sample) if sample else None
        references = set(re.findall(r"\bE[1-5]\b", question.upper()))
        body_texts = snapshot.get("body_texts", {})
        asks_for_body = (
            "正文" in question and ("原文" in question or "写了什么" in question)
            and len(references) == 1 and (reference := next(iter(references))) in body_texts
        )
        if asks_for_body:
            value = {
                "text": f"所选正文（{snapshot['label']}）：{body_texts[reference]}",
                "references": [reference],
                "focus": reference,
            }
        elif sample_answer is not None:
            value = sample_answer
        elif sources := (snapshot.get("generation") or {}).get("previous_local_sources"):
            value = {
                "text": "上一轮使用了以下教学资料。可打开对应条目查看出处。",
                "references": [source["reference"] for source in sources],
                "focus": None, "knowledge_refs": sources,
            }
        elif not size_intent(question) and (comparison := (snapshot.get("generation") or {}).get("comparison_references")):
            value = answer_comparison(
                comparison, snapshot["evidence"], sample,
                annotation_only=not comparison_references(question),
            )
        else:
            value = executor(question, snapshot["evidence"], previous, snapshot["model"])
        if (local_reason := (snapshot.get("generation") or {}).get("local_only")) and isinstance(value, dict):
            if ("模型分数为" in value["text"] or "该项分数缺失" in value["text"]) and not re.search(
                r"分数|读数|模型响应|原值|原标注", question,
            ):
                value = {"text": "本机没有能回答这道问题的资料。", "references": [], "focus": None}
            reason = {
                "private": "本轮涉及个人情况、当前影像或私有资料。",
                "source": "本轮使用本机正文、引用或非内置样例。",
                "unclear": "当前问题无法使用所选服务，请明确公开教学主题。",
            }.get(local_reason, "")
            value["text"] = reason + "本轮由 Vision 本机资料与规则回答。\n" + value["text"]
            if local_reason == "context":
                value = {"text": "本轮由 Vision 本机规则处理。请说明你想问的术语，或贴出要核对的那句话。",
                         "references": [], "focus": None}
        if not isinstance(value, dict) or set(value) not in (
            {"text", "references", "focus"},
            {"text", "references", "focus", "knowledge_refs"},
        ):
            raise ValueError("invalid local result")
        evidence_refs = {item["reference"] for item in snapshot["evidence"]}
        allowed = set(evidence_refs)
        knowledge_refs = value.get("knowledge_refs", [])
        if not isinstance(knowledge_refs, list) or any(
            not isinstance(x, dict)
            or x.get("reference") not in FOLLOWUP_KNOWLEDGE_IDS
            or not isinstance(x.get("entry"), dict)
            or x["entry"].get("knowledge_id") != x["reference"]
            or not isinstance(x.get("catalog_sha256"), str)
            or not isinstance(x.get("corpus_version"), str)
            for x in knowledge_refs
        ):
            raise ValueError("invalid knowledge snapshot")
        allowed |= {x["reference"] for x in knowledge_refs}
        if (
            not isinstance(value["text"], str)
            or not isinstance(value["references"], list)
            or not set(value["references"]).issubset(allowed)
            or {x for x in value["references"] if x.startswith("K")}
            != {x["reference"] for x in knowledge_refs}
            or value["focus"] not in (None, *evidence_refs)
        ):
            raise ValueError("invalid local references")
        if sample_answer is not None or (sample and (snapshot.get("generation") or {}).get("comparison_references")):
            value["sample_source"] = sample
        elif sample and value["focus"] in evidence_refs and any(word in question for word in ("原标注", "依据", "来源")):
            value["sample_source"] = sample
            if not asks_for_body and not knowledge_refs:
                item = next(item for item in snapshot["evidence"] if item["reference"] == value["focus"])
                if answer := answer_annotation_question(question, sample, item):
                    value["text"] = answer
        with engine.begin() as conn:
            lock(conn, owner, run_id, body_key)
            active = conn.execute(
                text(
                    "SELECT EXISTS(SELECT 1 FROM vision_sessions WHERE token_hash=:token AND user_id=:owner AND expires_at>now())"
                ),
                {"token": session_hash, "owner": owner},
            ).scalar_one()
            try:
                same = context(conn, run_id, owner, base)["key"] == body_key
            except HTTPException:
                same = False
            if active and same:
                conn.execute(
                    text(
                        "UPDATE vision_followup_turns SET status='succeeded',answer=CAST(:answer AS jsonb),focus=:focus,finished_at=now() WHERE id=:id AND owner_id=:owner AND run_id=:run AND body_key=:key AND status='pending'"
                    ),
                    {
                        "id": turn_id,
                        "owner": owner,
                        "run": run_id,
                        "key": body_key,
                        "answer": json.dumps(value, ensure_ascii=False),
                        "focus": value["focus"],
                    },
                )
            else:
                conn.execute(
                    text(
                        "UPDATE vision_followup_turns SET status='failed',error_code='identity_changed',finished_at=now() WHERE id=:id AND status='pending'"
                    ),
                    {"id": turn_id},
                )
    except Exception:  # noqa: BLE001 - never log question or local context
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE vision_followup_turns SET status='failed',error_code='local_failed',finished_at=now() WHERE id=:id AND status='pending'"
                    ),
                    {"id": turn_id},
                )
        except SQLAlchemyError:
            pass  # Stale pending is later resolved as interrupted.


@router.get("/research-runs/{run_id}/followups/{turn_id}/knowledge/{reference}")
def read_knowledge_snapshot(
    run_id: uuid.UUID,
    turn_id: uuid.UUID,
    reference: str,
    request: Request,
    base: str = "machine",
):
    user = current(request)
    if reference not in FOLLOWUP_KNOWLEDGE_IDS:
        raise HTTPException(404, "引用不存在")
    try:
        with request.app.state.engine.connect() as conn:
            scope = context(conn, run_id, user["id"], base)
            answer = conn.execute(
                text(
                    "SELECT run_id,body_key,answer,generation,quotes FROM vision_followup_turns WHERE id=:id AND owner_id=:owner AND run_id=:run AND body_key=:key AND status='succeeded' AND NOT deleted AND superseded_by IS NULL"
                ),
                {
                    "id": turn_id,
                    "owner": user["id"],
                    "run": run_id,
                    "key": scope["key"],
                },
            ).mappings().first()
            if not answer or not turn_readable(conn, request.app.state.generation_services, user["id"], answer):
                raise HTTPException(404, "引用不存在或无权访问")
            answer = answer["answer"]
        if not isinstance(answer, dict):
            raise HTTPException(404, "引用不存在或无权访问")
        found = [
            x
            for x in answer.get("knowledge_refs", [])
            if isinstance(x, dict) and x.get("reference") == reference
        ]
        if len(found) != 1:
            raise HTTPException(404, "引用不存在或无权访问")
        reader = getattr(
            request.app.state, "followup_snapshot_reader", lambda value: value
        )
        try:
            return {"snapshot": reader(found[0])}
        except (OSError, ValueError):
            raise HTTPException(503, "引用原文读取失败") from None
    except SQLAlchemyError as exc:
        raise HTTPException(503, "引用服务暂不可用") from exc


@router.get("/research-runs/{run_id}/followups/{turn_id}/literature/{citation_id}")
def read_generation_citation(
    run_id: uuid.UUID, turn_id: uuid.UUID, citation_id: str, request: Request,
    base: str = "machine", body_key: str = "",
):
    owner = current(request)["id"]
    services = request.app.state.generation_services
    try:
        with request.app.state.engine.connect() as conn:
            scope = context(conn, run_id, owner, base)
            if scope["key"] != body_key:
                raise HTTPException(409, "正文身份已变化")
            row = conn.execute(text("""
                SELECT run_id,body_key,answer,generation,quotes,operation_id FROM vision_followup_turns
                WHERE id=:turn AND run_id=:run AND owner_id=:owner AND body_key=:key
                AND requested_mode='knowledge' AND status='succeeded' AND NOT deleted
                AND superseded_by IS NULL
            """), {"turn": turn_id, "run": run_id, "owner": owner, "key": body_key}).mappings().first()
            if row and not turn_readable(conn, services, owner, row):
                raise HTTPException(403, "本轮原文暂不可用或已撤权")
        if not row or (row["generation"] or {}).get("contract") != FIVE_LABEL_CONTRACT:
            raise HTTPException(404, "引用不存在或无权访问")
        if binding := row["generation"].get(vision_knowledge.MARKER):
            frozen = next((item for item in row["answer"]["literature"] if item["id"] == citation_id), None)
            if not frozen:
                raise HTTPException(404, "引用不存在或无权访问")
            still_bound = knowledge_binding(request, owner, run_id, base, body_key, row["generation"])
            with request.app.state.engine.connect() as conn:
                client = check_knowledge_revisit(conn, services, owner, run_id, binding, still_bound)
            proof = next((item for item in row["generation"]["receipt"]["citations"]
                          if item["citation_id"] == citation_id), None)
            citation = vision_knowledge.resolve_citation(client, binding, row["operation_id"], frozen, proof)
            with request.app.state.engine.connect() as conn:
                check_knowledge_revisit(conn, services, owner, run_id, binding, still_bound)
            return {"run_id": str(run_id), "turn_id": str(turn_id), "body_key": body_key, "citation": citation}
        if (not services or not services.five_label_for(owner, run_id) or not services.configured("knowledge")
                or not services.grants.permits(str(owner), str(run_id), "knowledge", "revisit")):
            raise HTTPException(403, "本轮原文暂不可用或已撤权")
        approved = next((item.snapshot() for item in services.catalog() if item.id == citation_id), None)
        frozen = next((item for item in row["answer"]["literature"] if item["id"] == citation_id), None)
        if not frozen:
            raise HTTPException(404, "引用不存在或无权访问")
        if (row["generation"]["payload"].get("knowledge_scope") != services.scope()
                or approved != frozen):
            raise HTTPException(409, "原文或资料版本已变化")
        return {"run_id": str(run_id), "turn_id": str(turn_id), "body_key": body_key, "citation": frozen}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "引用原文暂不可用") from exc


@router.get("/research-runs/{run_id}/followup-bases")
def list_bases(run_id: uuid.UUID, request: Request):
    owner = current(request)["id"]
    try:
        with request.app.state.engine.begin() as conn:
            record = owned_record(conn, run_id, owner)
            choices = draft_followup_bases.choices(conn, run_id, owner, record)
            rows = conn.execute(text("""
                SELECT body_key,count(*) FROM vision_followup_turns
                WHERE owner_id=:owner AND run_id=:run AND NOT deleted AND superseded_by IS NULL
                GROUP BY body_key
            """), {"owner": owner, "run": run_id})
            counts = {body_key: count for body_key, count in rows}
            conversations = []
            if counts:
                machine_key = None
                if any(key.startswith("machine:") for key in counts):
                    try:
                        _, source_digest = owned_base(conn, run_id, owner)
                        machine_key = "machine:" + source_digest
                    except HTTPException as exc:
                        if exc.status_code != 409:
                            raise
                if machine_key in counts:
                    conversations.append({
                        "base": "machine", "body_key": machine_key,
                        "label": "机器原稿", "turns": counts[machine_key],
                    })
                drafts = ([choices["current"]] if choices["current"] else []) + choices["history"]
                for item in drafts:
                    if item["key"] in counts:
                        conversations.append({
                            "base": item["key"], "body_key": item["key"],
                            "label": f"同步草稿 · #{item['revision']}", "turns": counts[item["key"]],
                        })
                revisions = conn.execute(text("""
                    SELECT id,number,content_digest,source_digest FROM vision_revisions
                    WHERE owner_id=:owner AND run_id=:run ORDER BY number DESC
                """), {"owner": owner, "run": run_id})
                for revision, number, content, source in revisions:
                    body_key = f"revision:{revision}:{content}:{source}"
                    if body_key in counts:
                        conversations.append({
                            "base": str(revision), "body_key": body_key,
                            "label": f"已保存版本 v{number}", "turns": counts[body_key],
                        })
            return {"run_id": str(run_id), **choices, "conversations": conversations}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "正文列表暂不可用") from exc


@router.get("/research-runs/{run_id}/followups")
def list_turns(run_id: uuid.UUID, request: Request, base: str = "machine", history_view: bool = False):
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            scope = context(conn, run_id, user["id"], base)
            lock(conn, user["id"], run_id, scope["key"])
            if not history_view and not scope.get("read_only"):
                expire_pending(conn, user["id"], run_id, scope["key"])
            rows = (
                conn.execute(
                    text(
                        "SELECT id,run_id,body_key,operation_id,question,status,answer,error_code,created_at,quotes,requested_mode,generation FROM vision_followup_turns WHERE owner_id=:owner AND run_id=:run AND body_key=:key AND NOT deleted AND superseded_by IS NULL ORDER BY created_at,id"
                    ),
                    {"owner": user["id"], "run": run_id, "key": scope["key"]},
                )
                .mappings()
                .all()
            )
            return {
                "run_id": str(run_id),
                "base": base,
                "body_key": scope["key"],
                "label": scope["label"],
                "read_only": history_view or scope.get("read_only", False),
                "sample_questions": sample_questions(scope),
                "items": [
                    view_turn(row) for row in rows
                    if turn_readable(conn, request.app.state.generation_services, user["id"], row)
                ],
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "追问服务暂不可用") from exc


def production_knowledge_approval(services, owner, run, base, scope):
    client = services.vision_knowledge
    if base != "machine" or not client or not services.grants.daily_write_ready:
        return None
    revision = client.body_revision(run, scope["key"])
    approval = services.grants.knowledge_approval(owner, revision=revision)
    sample = sample_for_body(scope) if approval is not None else None
    if not sample:
        return None
    sample_id = sample["sample_id"]
    try:
        if not services.grants.daily.can_issue(services.vision_knowledge.actor(owner), approval):
            return None
        item = next((item for item in sample_catalog() if item["id"] == sample_id), None)
        if not item or (item.get("input_sha256"), item.get("sha256")) != REGISTERED_SAMPLE_HASHES[sample_id]:
            return None
        approved_sample_bytes(item)
    except (HTTPException, OSError, ValueError, TypeError, KeyError):
        return None
    return {"sample_id": sample_id, **approval}



def submit(conn, user, run_id, base, question, operation_id, retry_id=None, expected_key=None,
           reference=None, quotes=(), mode="local", services=None, generation_contract=None, parent=None,
           knowledge_submission_enabled=True, knowledge_followup_required=False):
    scope = context(conn, run_id, user["id"], base)
    if expected_key is not None and expected_key != scope["key"]:
        raise HTTPException(409, "正文已变化，请重新选择")
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:operation, 34))"),
        {"operation": f"{user['id']}:{run_id}:{operation_id}"},
    )
    lock(conn, user["id"], run_id, scope["key"])
    expire_pending(conn, user["id"], run_id, scope["key"])
    if retry_id is not None:
        original = (
            conn.execute(
                text(
                    "SELECT id,question,status,deleted,superseded_by,focus,quotes,requested_mode,generation FROM vision_followup_turns WHERE id=:id AND owner_id=:owner AND run_id=:run AND body_key=:key FOR UPDATE"
                ),
                {
                    "id": retry_id,
                    "owner": user["id"],
                    "run": run_id,
                    "key": scope["key"],
                },
            )
            .mappings()
            .first()
        )
        if original is None:
            raise HTTPException(404, "问题不存在或无权访问")
        if (original["generation"] or {}).get(vision_knowledge.MARKER):
            raise HTTPException(409, "请查看原操作，或从输入框主动提交新问题")
        question = original["question"]
        reference = original["focus"]
        mode = original["requested_mode"]
    fingerprint = hashlib.sha256(
        json.dumps(
            {
                "key": scope["key"],
                "question": question,
                "retry": str(retry_id) if retry_id else None,
                **({"reference": reference} if reference else {}),
                **({"quotes": [item.model_dump() for item in quotes]} if quotes else {}),
                **({"parent": str(parent)} if parent else {}),
                **({"mode": mode} if mode != "local" else {}),
                **({"generation_contract": generation_contract} if generation_contract else {}),
            },
            ensure_ascii=False,
            sort_keys=True,
        ).encode()
    ).hexdigest()
    prior = (
        conn.execute(
            text(
                "SELECT id,fingerprint,status FROM vision_followup_turns WHERE owner_id=:owner AND run_id=:run AND operation_id=:op"
            ),
            {"owner": user["id"], "run": run_id, "op": operation_id},
        )
        .mappings()
        .first()
    )
    if prior:
        if prior["fingerprint"] != fingerprint:
            raise HTTPException(409, "操作标识与请求不一致")
        return scope, prior["id"], False, None, question
    if parent is not None:
        raise HTTPException(422, "请作为新问题提交，知识增强会重新检索")
    if knowledge_followup_required and mode != "knowledge":
        raise HTTPException(422, "生产追问须使用知识增强")
    if mode == "knowledge" and not knowledge_submission_enabled:
        raise HTTPException(503, "知识增强未启用")
    approval = None
    if mode == "knowledge" and services and isinstance(services.grants, ProductionAccess):
        approval = production_knowledge_approval(services, user["id"], run_id, base, scope)
        if approval is None or quotes or not vision_knowledge.scoped_client(services, user["id"], run_id):
            raise HTTPException(403, "当前账号或样例未获知识增强许可")
    outbound_question = question
    public_intent = None
    image_score = False
    previous_source_turn = None
    local_only = None
    laterality = bool(LATERALITY_QUERY.search(question))
    if laterality:
        if mode != "local":
            local_only = "private"
        mode, parent = "local", None
    elif mode != "local" and services and services.private_learning_only:
        if not services.five_label_for(user["id"], run_id):
            raise HTTPException(403, "当前账号尚无外部学习服务许可")
        if retry_id is not None and (original["generation"] or {}).get("learning_policy") != "public-sample-v1":
            raise HTTPException(409, "请在当前输入框重新选择学习方式")
        eligible_source = base == "machine" and sample_for_body(scope) and not quotes
        if eligible_source:
            labels = ordered_references(question, aliases=PUBLIC_TOPIC_ALIASES)
            previous = recent_public_context(conn, user["id"], run_id, services=services) if public_context_required(question) else {}
            image_score = mode == "qwen" and public_image_score_question(question, labels)
            public_intent = image_score or complete_public_question(
                question, labels, mode=mode, previous_labels=previous.get("labels", ()),
                previous_question=previous.get("question"),
            )
            parent = None
            if public_intent and effusion_location_question(public_intent[0], public_intent[1]):
                reference = None
            if public_intent:
                previous_source_turn = previous.get("id")
        if public_intent is None:
            if not eligible_source:
                local_only = "source"
            else:
                local_only = ("private" if private_or_case_question(question)
                              else "context" if mode == "knowledge" and public_context_required(question) else "unclear")
            mode, parent = "local", None
        else:
            outbound_question = public_intent[0]
    mass_size = mass_size_requested(outbound_question) or bool(
        public_intent and size_intent(outbound_question) == "term_size" and public_intent[1] == ["E5"]
    )
    if mode != "local" and not public_intent and size_intent(question) and (
        not mass_size or not services or not services.five_label_for(user["id"], run_id)
        or mode == "knowledge" and not services.vision_knowledge
    ):
        raise HTTPException(422, "这类尺寸问题由本机资料与规则核对")
    if scope.get("read_only") and retry_id is None:
        raise HTTPException(409, "旧草稿会话只读，请选择当前正文")
    if retry_id is not None and (
        original["status"] != "failed"
        or original["deleted"]
        or original["superseded_by"] is not None
    ):
        raise HTTPException(409, "该问题不能重试")
    rag = bool(mode == "knowledge" and services and services.vision_knowledge)
    if knowledge_followup_required and mode == "knowledge" and not rag:
        raise HTTPException(503, "知识增强未配置")
    pending = conn.execute(
        text(
            "SELECT EXISTS(SELECT 1 FROM vision_followup_turns WHERE owner_id=:owner AND run_id=:run "
            "AND body_key=:key AND status='pending' AND "
            "NOT (COALESCE((generation->'vision_knowledge'->>'uncertain')::boolean,false) OR "
            "COALESCE((generation->'vision_knowledge'->>'receipt_accepted')::boolean,false)))"
        ),
        {"owner": user["id"], "run": run_id, "key": scope["key"]},
    ).scalar_one()
    if pending:
        raise HTTPException(409, "请等待当前问题完成")
    frozen_quotes = []
    if retry_id is not None:
        frozen_quotes = original["quotes"]
        if any(quote["kind"] == "answer" and not source_readable(conn, services, user["id"], quote["reference"])
               for quote in frozen_quotes):
            raise HTTPException(404, "引用来源不存在或无权访问")
    elif quotes:
        frozen_quotes = freeze_quotes(
            conn, user["id"], owned_record(conn, run_id, user["id"]), quotes, context, services
        )
    latest = None
    if mode == "local":
        latest = conn.execute(text("""
            SELECT run_id,body_key,generation,quotes,focus,answer->'references' AS refs FROM vision_followup_turns
            WHERE owner_id=:owner AND run_id=:run AND body_key=:key AND status='succeeded'
              AND requested_mode='local' AND NOT deleted AND superseded_by IS NULL
            ORDER BY created_at DESC,id DESC LIMIT 1
        """), {"owner": user["id"], "run": run_id, "key": scope["key"]}).mappings().first()
        if latest and not turn_readable(conn, services, user["id"], latest):
            latest = None
    explicit_focus = reference or next((
        quote["reference"] for quote in frozen_quotes
        if quote["run_id"] == str(run_id) and quote["body_key"] == scope["key"] and quote["kind"] == "body"
    ), None)
    previous = explicit_focus or (latest["focus"] if latest else None)
    if mode == "local" and size_intent(question) == "image_measurement":
        prior_focus = conn.execute(text("""
            SELECT run_id,body_key,generation,quotes,COALESCE(focus, CASE
                WHEN generation->'receipt'->>'retrieval_status'='hit'
                  AND jsonb_array_length(generation->'vision_knowledge'->'payload'->'labels')=1
                THEN generation->'vision_knowledge'->'payload'->'labels'->>0 END) AS focus
            FROM vision_followup_turns
            WHERE owner_id=:owner AND run_id=:run AND body_key=:key AND status='succeeded'
              AND NOT deleted AND superseded_by IS NULL
            ORDER BY created_at DESC,id DESC LIMIT 1
        """), {"owner": user["id"], "run": run_id, "key": scope["key"]}).mappings().first()
        recent_focus = prior_focus["focus"] if prior_focus and turn_readable(conn, services, user["id"], prior_focus) else None
        labels = recent_public_context(conn, user["id"], run_id, body=scope["key"], services=services).get("labels", []) if not recent_focus else []
        previous = explicit_focus or recent_focus or (labels[0] if len(labels) == 1 else None)
    generation = None
    if mode == "local":
        if retry_id is not None:
            comparison = (original["generation"] or {}).get("comparison_references", [])
        else:
            prior_refs = (latest["refs"] or []) if latest else []
            inherited = prior_refs if reference is None or reference in prior_refs else []
            comparison = comparison_references(question, inherited)
        wants_concepts = local_clinical_question(question) or canonical_learning(
            question, ordered_references(question), mode="qwen",
        ) or requests_concept(question) and not any(
            word in question for word in ("原标注", "分数", "读数", "模型响应", "原值")
        )
        if comparison and not laterality and not size_intent(question) and not wants_concepts:
            generation = {"comparison_references": comparison}
        if source_followup_question(question):
            sources = recent_local_sources(conn, user["id"], run_id, scope["key"], services)
            named = set(ordered_references(question, aliases=PUBLIC_TOPIC_ALIASES))
            if named:
                allowed = {"K" + label[1:] for label in named}
                if named & {"E3", "E4"}:
                    allowed.add("K9")
                if "E4" in named:
                    allowed.update(("K7", "K8"))
                if "E5" in named:
                    allowed.add("K6")
                sources = [source for source in sources if source["reference"] in allowed]
            if sources:
                generation = {"previous_local_sources": sources}
    else:
        if retry_id is not None and not public_intent:
            generation = {key: original["generation"][key] for key in ("payload", "contract", "learning_policy", "public_natural")
                          if key in original["generation"]}
        elif rag:
            labels = public_intent[1] if public_intent else list(dict.fromkeys(
                ([reference] if reference else []) + ordered_references(question)
            ))
            binding = vision_knowledge.prepare(
                conn, services, user["id"], owned_record(conn, run_id, user["id"]), run_id, scope["key"],
                operation_id, outbound_question, labels, None,
            )
            if approval is not None:
                binding["daily_approval"] = {**approval, "dispatch_deadline": int(datetime.now(UTC).timestamp()) + 60}
            if public_intent:
                intent = canonical_learning(question, labels, mode=mode)
                binding["public_intent"] = intent[0] if intent else None
            generation = {"contract": FIVE_LABEL_CONTRACT, vision_knowledge.MARKER: binding}
        elif image_score:
            wanted = set(public_intent[1])
            generation = {"contract": FIVE_LABEL_CONTRACT, "public_image_score": True, "payload": {
                "question": outbound_question,
                "evidence": [item for item in wire_evidence(scope["evidence"]) if item["reference"] in wanted],
            }}
        elif public_intent and not mass_size:
            public_labels = set(public_intent[1])
            generation = {"contract": FIVE_LABEL_CONTRACT, "public_natural": True, "payload": {
                "question": outbound_question,
                "evidence": [item for item in evidence_items([None] * 5) if item["reference"] in public_labels],
            }}
        elif generation_contract or (services and services.five_label_for(user["id"], run_id)):
            if not services or not services.five_label_for(user["id"], run_id):
                generation = {"contract": FIVE_LABEL_CONTRACT, "payload": {}}
            else:
                generation = five_label_generation(
                    conn, user, run_id, scope,
                    "多大才算肿块" if mass_size and not mass_size_requested(outbound_question) else outbound_question,
                    mode, None if public_intent else reference, services,
                )
        else:
            history = conn.execute(text("""
                SELECT id,run_id,body_key,generation,quotes,question,answer->>'text' AS answer FROM vision_followup_turns
                WHERE owner_id=:owner AND run_id=:run AND body_key=:key AND status='succeeded'
                  AND requested_mode=:mode AND NOT deleted AND superseded_by IS NULL
                ORDER BY created_at DESC,id DESC LIMIT 2
            """), {"owner": user["id"], "run": run_id, "key": scope["key"], "mode": mode}).mappings().all()
            visible = [row for row in reversed(history) if turn_readable(conn, services, user["id"], row)]
            generation = {"payload": followup_payload(
                services, mode, question, scope["evidence"],
                [{key: row[key] for key in ("question", "answer")} for row in visible],
            )}
            if visible:
                generation["history_turns"] = [str(row["id"]) for row in visible]
    if mode != "local" and public_intent:
        generation["learning_policy"] = "public-sample-v1"
    if previous_source_turn is not None and generation is not None:
        generation["daily_context_turn"] = str(previous_source_turn)
        if source_followup_question(question):
            generation["previous_source_turn"] = str(previous_source_turn)
    if local_only:
        generation = {**(generation or {}), "local_only": local_only}
    scope.update(requested_mode=mode, generation=generation)
    if base.startswith("draft:"):
        draft_followup_bases.freeze(conn, run_id, user["id"], base, scope)
    turn_id = uuid.uuid4()
    conn.execute(
        text(
            "INSERT INTO vision_followup_turns(id,owner_id,run_id,body_key,operation_id,question,fingerprint,status,retry_of,focus,quotes,requested_mode,generation) VALUES(:id,:owner,:run,:key,:op,:question,:fingerprint,'pending',:retry,:focus,CAST(:quotes AS jsonb),:mode,CAST(:generation AS jsonb))"
        ),
        {
            "id": turn_id,
            "owner": user["id"],
            "run": run_id,
            "key": scope["key"],
            "op": operation_id,
            "question": question,
            "fingerprint": fingerprint,
            "retry": retry_id,
            "focus": reference,
            "quotes": json.dumps(frozen_quotes, ensure_ascii=False),
            "mode": mode, "generation": json.dumps(generation, ensure_ascii=False) if generation else None,
        },
    )
    if retry_id is not None:
        conn.execute(
            text("UPDATE vision_followup_turns SET superseded_by=:new WHERE id=:old"),
            {"new": turn_id, "old": retry_id},
        )
    return scope, turn_id, True, previous, question


def recent_local_sources(conn, owner, run, body, services):
    row = conn.execute(text("""
        SELECT run_id,body_key,generation,quotes,answer->'knowledge_refs' AS sources
        FROM vision_followup_turns
        WHERE owner_id=:owner AND run_id=:run AND body_key=:body AND status='succeeded'
          AND NOT deleted AND superseded_by IS NULL
        ORDER BY created_at DESC,id DESC LIMIT 1
    """), {"owner": owner, "run": run, "body": body}).mappings().first()
    sources = row["sources"] if row and turn_readable(conn, services, owner, row) else None
    return sources if isinstance(sources, list) else []


def recent_public_context(conn, owner, run, *, body=None, services=None):
    row = conn.execute(text("""
        SELECT turn.id,turn.run_id,turn.body_key,turn.generation,turn.quotes
        FROM vision_followup_turns AS turn
        JOIN vision_research_runs AS source ON source.id=turn.run_id AND source.owner_id=turn.owner_id
        WHERE turn.owner_id=:owner AND source.record_id=:record AND turn.status='succeeded'
          AND (CAST(:body AS text) IS NULL OR (turn.run_id=:run AND turn.body_key=:body))
          AND NOT turn.deleted AND turn.superseded_by IS NULL
        ORDER BY turn.created_at DESC,turn.id DESC LIMIT 1
    """), {"owner": owner, "record": owned_record(conn, run, owner), "run": run, "body": body}).mappings().first()
    if not row or not turn_readable(conn, services, owner, row):
        return {}
    generation = row["generation"] or {}
    if generation.get("learning_policy") != "public-sample-v1":
        return {}
    payload = (generation.get(vision_knowledge.MARKER) or {}).get("payload") or generation.get("payload") or {}
    return {"id": row["id"], "labels": payload.get("labels", [
        item["reference"] for item in payload.get("evidence", [])
    ]), "question": payload.get("question")}


def five_label_generation(conn, user, run_id, scope, question, mode, reference, services):
    preceding = conn.execute(text("""
        SELECT run_id,body_key,generation,quotes
        FROM vision_followup_turns
        WHERE owner_id=:owner AND run_id=:run AND body_key=:key AND status='succeeded'
          AND generation->>'contract'=:contract AND NOT deleted AND superseded_by IS NULL
        ORDER BY created_at DESC,id DESC LIMIT 1
    """), {"owner": user["id"], "run": run_id, "key": scope["key"], "contract": FIVE_LABEL_CONTRACT}).mappings().first()
    preceding = preceding["generation"].get("payload", {}) if preceding and turn_readable(conn, services, user["id"], preceding) else {}
    prior_refs = preceding.get("references", [item["reference"] for item in preceding.get("evidence", [])])
    return {"contract": FIVE_LABEL_CONTRACT, "payload": five_label_payload(
        services, mode, question, scope["evidence"], reference,
        prior_refs,
        include_scores=not services.private_learning_only and (
            scope["source_snapshot"].get("is_synthetic") is True or sample_for_body(scope) is not None
        ),
    )}


def execute(
    request, background, user, run_id, base, question, operation_id, retry_id=None,
    expected_key=None, reference=None, quotes=(), mode="local", generation_contract=None, parent=None,
):
    services = request.app.state.generation_services
    try:
        with request.app.state.engine.begin() as conn:
            scope, turn_id, created, previous, question = submit(
                conn, user, run_id, base, question, operation_id, retry_id, expected_key, reference, quotes,
                mode, services, generation_contract, parent,
                knowledge_submission_enabled=getattr(request.app.state, "knowledge_submission_enabled", True),
                knowledge_followup_required=getattr(request.app.state, "knowledge_followup_required", False),
            )
        generation = scope.get("generation") or {}
        if created and vision_knowledge.MARKER in generation:
            background.add_task(
                vision_knowledge.dispatch, request.app.state.engine, user["id"], run_id, turn_id, scope["key"],
                operation_id, generation, services,
                knowledge_binding(request, user["id"], run_id, base, scope["key"], generation),
                knowledge_submission_binding(request, user["id"], run_id, base),
            )
        elif created and scope["requested_mode"] != "local":
            background.add_task(
                generated_followup, request.app.state.engine, run_id, user["id"], turn_id, base,
                scope["key"], session_digest(request.cookies[COOKIE]), scope["requested_mode"],
                scope["generation"], services, context, lambda scope: base == "machine" and sample_for_body(scope) is not None,
                getattr(request.app.state, "followup_streaming", False), operation_id,
            )
        elif created:
            background.add_task(
                generate,
                request.app.state.engine,
                turn_id,
                user["id"],
                run_id,
                base,
                scope["key"],
                session_digest(request.cookies[COOKIE]),
                scope,
                previous,
                question,
                getattr(request.app.state, "followup_executor", answer_question),
            )
        return {"id": str(turn_id), "created": created}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "追问服务暂不可用") from exc


def knowledge_binding(request, owner, run, base, body_key, generation=None):
    session_hash = session_digest(request.cookies[COOKIE])
    services = request.app.state.generation_services

    def still_bound(conn, binding, client):
        if (request.app.state.generation_services is not services
                or not active_generation_session(conn, owner, session_hash)):
            return False
        try:
            scope = context(conn, run, owner, base)
            record = owned_record(conn, run, owner)
        except HTTPException:
            return False
        if services and services.private_learning_only and binding.get("opaque_operation") and (
            base != "machine" or not sample_for_body(scope) or not services.five_label_for(owner, run)
        ):
            return False
        if scope["key"] != body_key or binding["scope"] != client.scope(owner, record, run, body_key):
            return False
        return daily_binding_readable(services, owner, run, body_key, binding) and dependencies_readable(
            conn, services, owner, generation or {}, ()
        )

    return still_bound


def knowledge_submission_binding(request, owner, run, base):
    services = request.app.state.generation_services

    def authorized(conn, binding, _client):
        if not getattr(request.app.state, "knowledge_submission_enabled", True):
            return False
        if not isinstance(services.grants, ProductionAccess):
            return True
        claim = binding.get("daily_approval")
        if not isinstance(claim, dict) or type(claim.get("dispatch_deadline")) is not int:
            return False
        deadline = claim["dispatch_deadline"]
        if datetime.now(UTC).timestamp() >= deadline:
            return False
        active = conn.execute(text("""
            SELECT id FROM vision_users WHERE id=:owner
              AND to_jsonb(vision_users)->>'disabled_at' IS NULL FOR SHARE
        """), {"owner": owner}).scalar_one_or_none()
        if active is None:
            return False
        try:
            approval = production_knowledge_approval(services, owner, run, base, context(conn, run, owner, base))
            if approval is None or claim != {**approval, "dispatch_deadline": deadline}:
                return False
            revision = binding["scope"]["body-revision"]
            account_approval = {key: approval[key] for key in ("approval_epoch", "expires_at")}

            def still_approved():
                return (
                    datetime.now(UTC).timestamp() < deadline
                    and request.app.state.generation_services is services
                    and getattr(request.app.state, "knowledge_submission_enabled", True)
                    and services.grants.knowledge_approval(owner, revision=revision) == account_approval
                )

            binding["daily_scope_epoch"] = services.grants.daily.issue(binding["scope"], approval, still_approved)
            if services.grants.ack and not services.grants.ack.wait_for_write(binding):
                return False
        except (HTTPException, OSError, ValueError, TypeError, KeyError):
            return False
        return still_approved() and (
            not services.grants.ack or services.grants.ack.permits(binding, write=True)
        )

    return authorized



def check_knowledge_revisit(conn, services, owner, run, binding, still_bound):
    client = vision_knowledge.scoped_client(services, owner, run)
    if (not client or not services.grants.permits(str(owner), str(run), "knowledge", "revisit")
            or not still_bound(conn, binding, client)):
        raise HTTPException(403, "本轮知识权限已撤销或正文已变化")
    return client


@router.get("/research-runs/{run_id}/followup-receipts/{operation_id}")
def read_followup_receipt(
    run_id: uuid.UUID, operation_id: uuid.UUID, request: Request, base: str, body_key: str,
    recover_failed: bool = False,
):
    owner = current(request)["id"]
    if recover_failed and request.headers.get("X-Vision-Receipt-Action") != "recover-failed":
        raise HTTPException(403, "请从对话明确查看原操作回执")
    services = request.app.state.generation_services
    engine = request.app.state.engine
    try:
        with engine.connect() as conn:
            scope = context(conn, run_id, owner, base)
            if scope["key"] != body_key:
                raise HTTPException(409, "正文身份已变化")
            row = conn.execute(text("""
                SELECT * FROM vision_followup_turns
                WHERE operation_id=:op AND owner_id=:owner AND run_id=:run AND body_key=:body
                  AND NOT deleted AND superseded_by IS NULL
            """), {"op": operation_id, "owner": owner, "run": run_id, "body": body_key}).mappings().first()
            binding = ((row["generation"] or {}).get(vision_knowledge.MARKER) if row else None)
            if not binding:
                raise HTTPException(404, "操作不存在或无权访问")
            if not turn_readable(conn, services, owner, row):
                raise HTTPException(403, "本轮知识权限已撤销或正文已变化")
            still_bound = knowledge_binding(request, owner, run_id, base, body_key, row["generation"])
            client = check_knowledge_revisit(conn, services, owner, run_id, binding, still_bound)
            recovering = False
            if recover_failed:
                if row["status"] == "succeeded" and row["generation"].get("receipt_recovery"):
                    return {"operation_id": str(operation_id), "status": row["status"], "turn": view_turn(row)}
                if not row["finished_at"] or not vision_knowledge.recoverable_threshold(row, binding):
                    raise HTTPException(409, "该失败记录不能查回展示")
                vision_knowledge.require_recovery_parent(conn, owner, run_id, body_key, binding)
                recovering = True
            elif row["status"] != "pending" or not binding["dispatched"]:
                return {"operation_id": str(operation_id), "status": row["status"], "turn": view_turn(row)}
        answer, error = vision_knowledge.remote_result(
            client, binding, operation_id,
            # Age can expose the lookup UI even while the original POST is still running.
            allow_missing_receipt=not recovering and bool(binding.get("uncertain")),
        )
        with engine.begin() as conn:
            check_knowledge_revisit(conn, services, owner, run_id, binding, still_bound)
            if recovering:
                vision_knowledge.require_recovery_parent(conn, owner, run_id, body_key, binding)
                vision_knowledge.recover_threshold(conn, row, answer)
            else:
                vision_knowledge.settle_receipt(conn, row["id"], row["generation"], answer, error)
            updated = conn.execute(text("""
                SELECT * FROM vision_followup_turns WHERE id=:id AND NOT deleted AND superseded_by IS NULL
            """), {"id": row["id"]}).mappings().first()
            if updated is None:
                raise HTTPException(404, "操作不存在或无权访问")
        turn = view_turn(updated)
        return {"operation_id": str(operation_id), "status": turn["status"], "turn": turn}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "回执暂不可用") from exc


@router.get("/research-runs/{run_id}/followup-events/{operation_id}")
async def followup_events(run_id: uuid.UUID, operation_id: uuid.UUID, request: Request, base: str, body_key: str):
    if not getattr(request.app.state, "followup_streaming", False):
        raise HTTPException(404, "操作事件暂不可用")
    if not (token := request.cookies.get(COOKIE)):
        raise HTTPException(401, "请登录")

    def snapshot(after_seq=None):
        owner = current(request)["id"]
        try:
            client = None
            with request.app.state.engine.connect() as conn:
                scope = context(conn, run_id, owner, base)
                if scope["key"] != body_key:
                    raise HTTPException(409, "正文身份已变化")
                row = conn.execute(text("""
                    SELECT run_id,body_key,status,generation,quotes FROM vision_followup_turns
                    WHERE operation_id=:op AND owner_id=:owner AND run_id=:run AND body_key=:body
                      AND NOT deleted AND superseded_by IS NULL
                """), {"op": operation_id, "owner": owner, "run": run_id, "body": body_key}).mappings().first()
                if row is None:
                    raise HTTPException(404, "操作不存在或无权访问")
                generation = row["generation"] or {}
                services = request.app.state.generation_services
                if not turn_readable(conn, services, owner, row):
                    raise HTTPException(403, "本轮知识权限已撤销或正文已变化")
                if binding := generation.get(vision_knowledge.MARKER):
                    still_bound = knowledge_binding(request, owner, run_id, base, body_key, row["generation"])
                    client = check_knowledge_revisit(conn, services, owner, run_id, binding, still_bound)
                elif generation.get("stream_preview") and (not services or not services.five_label_for(owner, run_id)):
                    raise HTTPException(403, "当前账号没有查看生成进度的许可")
                status = row["status"]
                preview = generation.get("stream_preview", "") if status == "pending" else ""
            cursor = None
            upstream_wait = False
            if client and status == "pending" and binding.get("dispatched"):
                progress = vision_knowledge.progress_preview(client, binding, operation_id, after_seq=after_seq)
                if progress is not None:
                    with request.app.state.engine.connect() as conn:
                        check_knowledge_revisit(conn, services, owner, run_id, binding, still_bound)
                    upstream_state, preview, cursor, upstream_wait = progress
                    if upstream_state != "pending":
                        status = "receipt_ready"
                else:
                    preview = None
            return {"operation_id": str(operation_id), "status": status, "preview": preview}, cursor, upstream_wait
        except SQLAlchemyError as exc:
            raise HTTPException(503, "处理状态暂不可用") from exc

    async def updates():
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 30
        previous = None
        cursor = None
        upstream_wait = False
        keep_alive = loop.time() + 5
        with read_slot(operation_id, session_digest(token)) as allowed, subscribe(operation_id) as signal:
            if not allowed:
                yield event({"operation_id": str(operation_id), "status": "busy", "preview": ""})
                return
            while loop.time() < deadline:
                if previous is not None:
                    if previous["status"] != "pending":
                        return
                    if not upstream_wait:
                        try:
                            await asyncio.wait_for(signal.wait(), 0.5)
                        except TimeoutError:
                            pass
                    signal.clear()
                if await request.is_disconnected():
                    return
                started = loop.time()
                try:
                    latest, next_cursor, upstream_wait = await to_thread.run_sync(snapshot, cursor)
                except HTTPException as exc:
                    if exc.status_code != 503:
                        yield event({"operation_id": str(operation_id), "status": "unavailable", "preview": ""})
                    return
                if upstream_wait and next_cursor == cursor and loop.time() - started < 0.1:
                    upstream_wait = False
                if latest["preview"] is None:
                    latest["preview"] = previous["preview"] if previous else ""
                if next_cursor is not None:
                    cursor = next_cursor
                if latest != previous:
                    yield event(latest)
                    previous = latest
                elif loop.time() >= keep_alive:
                    yield ": keep-alive\n\n"
                    keep_alive = loop.time() + 5

    return StreamingResponse(updates(), media_type="text/event-stream", headers={
        "Cache-Control": "no-store", "X-Accel-Buffering": "no",
    })


@router.post("/research-runs/{run_id}/followups", status_code=202)
def create_turn(
    run_id: uuid.UUID,
    body: Submission,
    request: Request,
    background: BackgroundTasks,
    operation_id: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    require_origin(request)
    user = current(request)
    if body.generation_contract and body.mode == "local":
        raise HTTPException(422, "生成合约需要明确的外部模式")
    return execute(
        request, background, user, run_id, body.base, body.question, operation_id,
        expected_key=body.body_key, reference=body.reference, quotes=body.quotes, mode=body.mode,
        generation_contract=body.generation_contract, parent=body.parent_operation_id,
    )


@router.post("/research-runs/{run_id}/followups/{turn_id}/retry", status_code=202)
def retry_turn(
    run_id: uuid.UUID,
    turn_id: uuid.UUID,
    body: RetryBody,
    request: Request,
    background: BackgroundTasks,
    operation_id: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    require_origin(request)
    user = current(request)
    return execute(
        request, background, user, run_id, body.base, None, operation_id, turn_id, body.body_key
    )


@router.delete("/research-runs/{run_id}/followups/{turn_id}")
def delete_turn(
    run_id: uuid.UUID, turn_id: uuid.UUID, request: Request, base: str = "machine"
):
    require_origin(request)
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            scope = context(conn, run_id, user["id"], base)
            if scope.get("read_only"):
                raise HTTPException(409, "旧草稿会话只读")
            lock(conn, user["id"], run_id, scope["key"])
            row = conn.execute(
                text(
                    "UPDATE vision_followup_turns SET deleted=true WHERE id=:id AND owner_id=:owner AND run_id=:run AND body_key=:key AND status='failed' AND superseded_by IS NULL RETURNING id"
                ),
                {
                    "id": turn_id,
                    "owner": user["id"],
                    "run": run_id,
                    "key": scope["key"],
                },
            ).first()
            if row is None:
                raise HTTPException(404, "失败问题不存在或无权访问")
            return {"deleted": True}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "追问服务暂不可用") from exc


@router.get("/research-runs/{run_id}/record-followups")
def record_turns(run_id: uuid.UUID, request: Request, cursor: str | None = None):
    from .e3_pilot import record_projection

    owner = current(request)["id"]
    session = request.cookies[COOKIE]
    try:
        with request.app.state.engine.begin() as conn:
            record = str(owned_record(conn, run_id, owner))
            page = decode_cursor(cursor, "record_followups", owner, session, record) if cursor is not None else None
            after_time, after_id = page["after"] if page else (None, None)
            keys = request.app.state.e3_query_keys
            pilot = request.app.state.e3_pilot
            e3_enabled = (keys and owner in keys.owners) or (not keys and pilot and str(owner) in pilot.actors)
            e3_rows = """
                UNION ALL
                SELECT a.operation_id,a.run_id,a.body_key,a.operation_id,a.request->>'intent',a.status,
                  NULL::jsonb,a.error_code,a.created_at,'[]'::jsonb,NULL::uuid,NULL::text,NULL::jsonb,'e3'
                FROM vision_e3_pilot_turns a JOIN runs r ON r.id=a.run_id
                WHERE a.owner_id=:owner AND a.record_id=:record
            """ if e3_enabled and conn.execute(text(
                "SELECT EXISTS (SELECT 1 FROM vision_schema_version WHERE version=26)"
            )).scalar_one() else ""
            rows = conn.execute(text(f"""
              WITH runs AS (
                SELECT id, run_number FROM vision_research_runs WHERE record_id=:record AND owner_id=:owner
              ), attempts AS (
                SELECT a.id,a.run_id,a.body_key,a.operation_id,a.question,
                  CASE WHEN a.status='pending' AND a.created_at < now()-interval '30 seconds'
                       AND NOT COALESCE((a.generation->'vision_knowledge'->>'dispatched')::boolean,false)
                       THEN 'failed' ELSE a.status END AS status,
                  a.answer,a.error_code,a.created_at,a.quotes,a.retry_of,a.requested_mode,a.generation,'local' AS source
                FROM vision_followup_turns a JOIN runs r ON r.id=a.run_id
                WHERE a.owner_id=:owner AND NOT a.deleted AND a.superseded_by IS NULL
                UNION ALL
                SELECT a.id,a.run_id,a.body_key,a.operation_id,a.question,a.status,
                  CASE WHEN a.status='approved' THEN a.response END,a.error_code,a.created_at,'[]'::jsonb,NULL::uuid,NULL::text,NULL::jsonb,'legacy'
                FROM vision_grounded_followups a JOIN runs r ON r.id=a.run_id WHERE a.owner_id=:owner
                UNION ALL
                SELECT a.id,a.run_id,a.body_key,a.operation_id,a.question,a.status,
                  CASE WHEN a.status='approved' THEN a.response END,a.error_code,a.created_at,'[]'::jsonb,NULL::uuid,NULL::text,NULL::jsonb,'legacy'
                FROM vision_grounded_recovery_deliveries a JOIN runs r ON r.id=a.run_id WHERE a.owner_id=:owner
                UNION ALL
                SELECT a.id,a.run_id,a.body_key,a.operation_id,a.question,a.status,
                  CASE WHEN a.status='approved' THEN a.response END,a.error_code,a.created_at,'[]'::jsonb,NULL::uuid,NULL::text,NULL::jsonb,'legacy'
                FROM vision_grounded_diagnostic_deliveries a JOIN runs r ON r.id=a.run_id WHERE a.owner_id=:owner
                {e3_rows}
              )
              SELECT a.*,r.run_number,v.number AS revision_number
              FROM attempts a JOIN runs r ON r.id=a.run_id
              LEFT JOIN vision_revisions v ON v.run_id=a.run_id AND v.owner_id=:owner
                AND v.id::text=split_part(a.body_key, ':', 2)
              WHERE (CAST(:after_time AS timestamptz) IS NULL OR
                (a.created_at,a.id)<(CAST(:after_time AS timestamptz),CAST(:after_id AS uuid)))
              ORDER BY a.created_at DESC,a.id DESC LIMIT 21
            """), {"record": record, "owner": owner, "after_time": after_time, "after_id": after_id}).mappings().all()
            readable = {row["id"] for row in rows[:20]
                        if turn_readable(conn, request.app.state.generation_services, owner, row)}
        items = []
        for row in rows[:20]:
            if row["id"] not in readable:
                continue
            view = view_turn(row)
            if row["source"] == "e3":
                try:
                    pilot_view = record_projection(request, row["run_id"], row["operation_id"])
                except HTTPException as exc:
                    if exc.status_code not in (403, 404, 409):
                        raise
                    continue
                view.update(question=pilot_view["question"], e3=pilot_view["turn"])
            items.append({
                **view, "run_id": str(row["run_id"]), "run_number": row["run_number"],
                "base": scope_base(row["body_key"]), "body_key": row["body_key"],
                "label": body_label(row["body_key"], row["revision_number"]), "source": row["source"],
            })
        next_cursor = None
        if len(rows) > 20:
            def position(row):
                return [row["created_at"].isoformat(), str(row["id"])]
            next_cursor = encode_cursor({
                "kind": "record_followups", "owner": str(owner), "scope": record,
                "high": page["high"] if page else position(rows[0]), "after": position(rows[19]),
            }, session)
        return {"record_id": record, "items": items, "next_cursor": next_cursor}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "影像对话暂不可用") from exc


@router.get("/research-runs/{run_id}/followups/{turn_id}/quotes/{index}")
def read_quote(run_id: uuid.UUID, turn_id: uuid.UUID, index: int, request: Request):
    owner = current(request)["id"]
    try:
        with request.app.state.engine.begin() as conn:
            record = str(owned_record(conn, run_id, owner))
            row = conn.execute(text("""
                SELECT run_id,body_key,generation,quotes FROM vision_followup_turns
                WHERE id=:turn AND run_id=:run AND owner_id=:owner AND NOT deleted
            """), {"turn": turn_id, "run": run_id, "owner": owner}).mappings().first()
            quotes = row["quotes"] if row and turn_readable(conn, request.app.state.generation_services, owner, row) else None
            if not quotes or not 0 <= index < len(quotes) or quotes[index]["record_id"] != record:
                raise HTTPException(404, "引用不存在或无权访问")
            return {"quote": quotes[index]}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "引用服务暂不可用") from exc


@router.get("/research-runs/{run_id}/followup-modes")
def followup_modes(run_id: uuid.UUID, request: Request):
    owner = current(request)["id"]
    services = request.app.state.generation_services
    try:
        with request.app.state.engine.begin() as conn:
            owned_record(conn, run_id, owner)
            enrolled = bool(services and services.five_label_for(owner, run_id))
            scope = context(conn, run_id, owner, "machine") if enrolled and services.private_learning_only else None
            targeted = enrolled and (scope is None or sample_for_body(scope) is not None)
            if targeted and isinstance(services.grants, ProductionAccess) and services.vision_knowledge:
                knowledge_approved = production_knowledge_approval(services, owner, run_id, "machine", scope) is not None
            else:
                knowledge_approved = targeted
    except SQLAlchemyError as exc:
        raise HTTPException(503, "追问模式暂不可用") from exc
    modes = {}
    required = getattr(request.app.state, "knowledge_followup_required", False)
    new_knowledge = vision_knowledge.scoped_client(services, owner, run_id)
    for mode in ("qwen", "knowledge"):
        if mode == "knowledge" and (not getattr(request.app.state, "knowledge_submission_enabled", True)
                                    or required and not (services and services.vision_knowledge)):
            modes[mode] = "not_configured"
        elif mode == "knowledge" and services and services.vision_knowledge:
            if not knowledge_approved:
                modes[mode] = "approval_required" if services.private_learning_only else "not_configured"
            elif not new_knowledge or not (
                services.grants.permits(str(owner), str(run_id), mode, "followup")
                and services.grants.permits(str(owner), str(run_id), mode, "revisit")
            ):
                modes[mode] = "approval_required"
            else:
                modes[mode] = "isolated" if new_knowledge.transport is not None else "ready"
        elif not services or not services.configured(mode):
            modes[mode] = "not_configured"
        elif services.private_learning_only and not targeted:
            modes[mode] = "approval_required"
        elif not services.grants.permits(str(owner), str(run_id), mode, "followup"):
            modes[mode] = ("not_configured" if services.five_label_targets is not None
                           and not targeted and not services.private_learning_only else "approval_required")
        else:
            modes[mode] = "isolated" if services.origin(mode) == "isolated" else "ready"
    keys = request.app.state.e3_query_keys
    pilot = request.app.state.e3_pilot
    e3_enabled = owner in keys.owners if keys else pilot and str(owner) in pilot.actors
    return {"run_id": str(run_id), "modes": modes,
            **({"knowledge_required": True} if required else {}),
            **({"followup_events": True} if getattr(request.app.state, "followup_streaming", False) else {}),
            **({"composer": FIVE_LABEL_CONTRACT} if targeted else {}),
            **({"invited_learning": True} if services and services.private_learning_only else {}),
            **({"vision_knowledge": True} if targeted and services.vision_knowledge else {}),
            **({"e3_pilot": True} if e3_enabled else {})}
