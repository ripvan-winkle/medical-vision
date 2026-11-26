"""Owner-bound minimal review drafts, with CAS and idempotent operation receipts."""

import hashlib
import json
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .daily_knowledge_access import visible_summary
from .identity import current, require_origin
from .run_contract import evidence_items

router = APIRouter(prefix="/api")
REFERENCES = tuple(f"E{i}" for i in range(1, 6))


class DraftItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str | None = Field(default=None, max_length=8192)
    opinion: Literal["未复核", "认可", "存疑", "不同意"]
    reason: str = Field(max_length=8192)


class DraftWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_revision: int = Field(ge=0)
    adopt_base: bool = False
    base_revision_id: uuid.UUID | None = None
    adopt_revision: bool = False
    continuation_source_id: uuid.UUID | None = None
    items: dict[str, DraftItem]
    note: str = Field(max_length=8192)
    summary: list[dict] | None = None


class DraftDiscard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base: str = Field(pattern=r"^[0-9a-f]{64}$")
    base_revision_id: uuid.UUID | None
    expected_revision: int = Field(gt=0)
    continuation_source_id: uuid.UUID | None = None


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def owned_record(conn, run_id, owner, *, lock_rows=True):
    lock = " FOR SHARE OF r,rec" if lock_rows else ""
    record = conn.execute(
        text(
            "SELECT r.record_id FROM vision_research_runs r JOIN vision_image_records rec ON rec.id=r.record_id AND rec.owner_id=r.owner_id WHERE r.id=:id AND r.owner_id=:owner" + lock
        ),
        {"id": run_id, "owner": owner},
    ).scalar_one_or_none()
    if record is None:
        raise HTTPException(404, "运行不存在或无权访问")
    return record


def owned_base(conn, run_id, owner, *, lock_rows=True):
    lock = " FOR SHARE OF r,rec,e,s" if lock_rows else ""
    row = (
        conn.execute(
            text(
                "SELECT r.id,r.record_id,r.status,e.items AS evidence,s.status AS stage_status,s.result FROM vision_research_runs r JOIN vision_image_records rec ON rec.id=r.record_id AND rec.owner_id=r.owner_id JOIN vision_research_evidence e ON e.run_id=r.id JOIN vision_research_stages s ON s.run_id=r.id AND s.name='explanation' WHERE r.id=:id AND r.owner_id=:owner" + lock
            ),
            {"id": run_id, "owner": owner},
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(409, "原稿或证据不可用")
    if row["stage_status"] != "succeeded":
        raise HTTPException(409, "运行和原稿尚未就绪")
    if row["status"] == "failed":
        stage_lock = " FOR SHARE" if lock_rows else ""
        stages = conn.execute(
            text(
                "SELECT name,status FROM vision_research_stages WHERE run_id=:id" + stage_lock
            ),
            {"id": run_id},
        ).all()
        if len(stages) != 5 or dict(stages) != {
            "prepare": "succeeded",
            "cv": "succeeded",
            "evidence": "succeeded",
            "explanation": "succeeded",
            "check": "failed",
        }:
            raise HTTPException(409, "运行和原稿尚未就绪")
    elif row["status"] != "succeeded":
        raise HTTPException(409, "运行和原稿尚未就绪")
    evidence = row["evidence"]
    result = row["result"]
    items = result.get("items") if isinstance(result, dict) else None
    if (
        not isinstance(evidence, list)
        or not isinstance(items, list)
        or len(evidence) != 5
        or len(items) != 5
    ):
        raise HTTPException(409, "原稿或证据不可用")
    try:
        by_ref = {x["reference"]: x for x in evidence}
        originals = {x["reference"]: x for x in items}
        if set(by_ref) != set(REFERENCES) or set(originals) != set(REFERENCES):
            raise ValueError("references")
        expected = evidence_items([by_ref[ref]["score"] for ref in REFERENCES])
        if any(by_ref[x["reference"]] != x for x in expected):
            raise ValueError("evidence")
        for ref in REFERENCES:
            original = originals[ref]
            if (
                original.get("label") != by_ref[ref]["label"]
                or "score" not in original
                or isinstance(original["score"], bool)
                or original.get("score") != by_ref[ref]["score"]
                or not isinstance(original.get("text"), str)
                or not original["text"].strip()
            ):
                raise ValueError("original")
    except (KeyError, TypeError, ValueError):
        raise HTTPException(409, "原稿与证据不匹配") from None
    base = digest({"run_id": str(run_id), "evidence": evidence, "originals": items})
    return row["record_id"], base


def cleanup_expired(engine):
    with engine.begin() as conn:
        if not conn.execute(
            text(
                "SELECT to_regclass('public.vision_review_drafts') IS NOT NULL AND to_regclass('public.vision_review_operations') IS NOT NULL"
            )
        ).scalar_one():
            return
        conn.execute(text("DELETE FROM vision_review_drafts WHERE expires_at<=now()"))
        conn.execute(
            text(
                "DELETE FROM vision_review_operations WHERE created_at<=now()-interval '30 days'"
            )
        )


def is_current_run(conn, run_id, record, owner):
    return conn.execute(text("""
        SELECT id FROM vision_research_runs r WHERE record_id=:record AND owner_id=:owner
        ORDER BY COALESCE((to_jsonb(r)->>'run_number')::integer, 1) DESC LIMIT 1
    """), {"record":record,"owner":owner}).scalar_one_or_none() == run_id


def reanalysis_draft_stamp(conn, run_id, owner):
    row = conn.execute(text("""
        SELECT revision, updated_at FROM vision_review_drafts
        WHERE run_id=:id AND owner_id=:owner AND expires_at>now()
    """), {"id":run_id,"owner":owner}).first()
    return {"revision":row.revision,"updated_at":row.updated_at.isoformat()} if row else {"revision":0,"updated_at":None}


def locked(conn, run_id):
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": "review:" + str(run_id)},
    )
    conn.execute(
        text("DELETE FROM vision_review_drafts WHERE run_id=:id AND expires_at<=now()"),
        {"id": run_id},
    )
    conn.execute(
        text(
            "DELETE FROM vision_review_operations WHERE run_id=:id AND created_at<=now()-interval '30 days'"
        ),
        {"id": run_id},
    )


def formal_draft_column(conn):
    return conn.execute(
        text(
            "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='vision_review_drafts' AND column_name='base_revision_id')"
        )
    ).scalar_one()


def draft_formal_head(conn, run_id, owner, draft_revision):
    return conn.execute(
        text("""
            SELECT v.id, v.parent_id, v.source_digest, v.content, v.source_snapshot,
                to_jsonb(v)->>'continuation_source_id' AS continuation_source_id,
                parent.content AS parent_content,
                EXISTS (
                    SELECT 1 FROM vision_revision_operations op
                    WHERE op.run_id=v.run_id AND op.owner_id=v.owner_id AND op.http_status IN (200, 201)
                      AND op.receipt->'revision'->>'id'=v.id::text
                      AND op.receipt->>'covered_draft_revision'=:draft_revision
                ) AS saved_draft
            FROM vision_revisions v
            LEFT JOIN vision_revisions parent
                ON parent.id=v.parent_id AND parent.run_id=v.run_id AND parent.owner_id=v.owner_id
            WHERE v.run_id=:run AND v.owner_id=:owner
            ORDER BY v.number DESC LIMIT 1
        """),
        {"run": run_id, "owner": owner, "draft_revision": str(draft_revision) if draft_revision else None},
    ).mappings().first()


def covered_revision(base, draft, head):
    if (not head or not draft or draft["base_token"] != base or head["source_digest"] != base
            or head["continuation_source_id"] != draft["continuation_source_id"]):
        return None
    if head["saved_draft"]:
        return str(head["id"])

    from .revisions import draft_fields, effective_content, initial_content

    if draft["base_revision_id"] == head["id"]:
        prior = head["content"]
    elif draft["base_revision_id"] != head["parent_id"]:
        return None
    elif head["parent_id"]:
        prior = head["parent_content"]
        if not prior:
            return None
    else:
        originals = head["source_snapshot"]["explanation"]["items"]
        prior = initial_content({item["reference"]: item for item in originals})

    draft_content = draft["content"]
    items = {ref: DraftItem.model_validate(draft_content["items"][ref]) for ref in REFERENCES}
    content = effective_content(prior, items, draft_content["note"], draft_content.get("summary"))
    return str(head["id"]) if content == draft_fields(head["content"]) else None


@router.get("/research-runs/{run_id}/draft")
def get_draft(run_id: uuid.UUID, request: Request, include_saved_coverage: bool = False):
    from .revisions import draft_fields

    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            owned_record(conn, run_id, user["id"])
            locked(conn, run_id)
            record, base = owned_base(conn, run_id, user["id"])
            has_formal = formal_draft_column(conn)
            formal_column = "base_revision_id" if has_formal else "NULL AS base_revision_id"
            row = (
                conn.execute(
                    text(
                        f"SELECT base_token,{formal_column},revision,content,updated_at,expires_at,to_jsonb(d)->>'continuation_source_id' AS continuation_source_id FROM vision_review_drafts d WHERE run_id=:id AND owner_id=:owner AND record_id=:record"
                    ),
                    {"id": run_id, "owner": user["id"], "record": record},
                )
                .mappings()
                .first()
            )
            formal_head = (
                draft_formal_head(conn, run_id, user["id"], row["revision"] if row else None)
                if has_formal and (row or include_saved_coverage) else None
            )
            verified_head = formal_head["id"] if formal_head and formal_head["source_digest"] == base else None
            saved_draft = (
                {"id": str(verified_head), "content": draft_fields(formal_head["content"])}
                if verified_head and row and formal_head["saved_draft"] and row["base_token"] == base
                and row["continuation_source_id"] == formal_head["continuation_source_id"] else None
            )
            draft=dict(row) if row else None
            if draft and draft["continuation_source_id"]:
                numbers=dict(conn.execute(text("""
                    SELECT id::text,number FROM vision_revisions WHERE run_id=:run AND owner_id=:owner
                """), {"run":run_id,"owner":user["id"]}).all())
                draft["continuation_source_number"]=numbers.get(draft["continuation_source_id"])
                draft["base_revision_number"]=numbers.get(str(draft["base_revision_id"]))
            elif draft:
                draft.pop("continuation_source_id",None)
            for entry in (draft, saved_draft):
                if entry:
                    entry["content"] = visible_summary(conn, request.app.state.generation_services, user["id"], entry["content"])
            return {
                "base": base,
                "draft": draft,
                **({"saved_draft": saved_draft} if saved_draft else {}),
                **({
                    "formal_head_id": verified_head,
                    "covered_revision_id": covered_revision(base, row, formal_head),
                } if include_saved_coverage else {}),
                "is_current_run": is_current_run(conn, run_id, record, user["id"]),
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "草稿服务暂不可用") from exc


@router.get("/research-runs/{run_id}/draft-operations/{operation_id}")
def get_operation(run_id: uuid.UUID, operation_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            owned_record(conn, run_id, user["id"])
            locked(conn, run_id)
            row = (
                conn.execute(
                    text(
                        "SELECT outcome,revision FROM vision_review_operations WHERE run_id=:id AND owner_id=:owner AND operation_id=:op"
                    ),
                    {"id": run_id, "owner": user["id"], "op": operation_id},
                )
                .mappings()
                .first()
            )
            if row is None:
                raise HTTPException(404, "操作结果尚未查到")
            return dict(row)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "草稿服务暂不可用") from exc


@router.post("/research-runs/{run_id}/draft/discard")
def discard_draft(
    run_id: uuid.UUID, request: Request, body: DraftDiscard,
    idempotency_key: Annotated[uuid.UUID | None, Header(alias="Idempotency-Key")] = None,
):
    require_origin(request)
    user = current(request)
    fingerprint = digest({"discard": body.model_dump(mode="json",exclude_none=True) | {"base_revision_id":str(body.base_revision_id) if body.base_revision_id else None}})
    try:
        with request.app.state.engine.begin() as conn:
            record = owned_record(conn,run_id,user["id"])
            locked(conn,run_id)
            params = {"id": run_id, "owner": user["id"], "op": idempotency_key}
            if idempotency_key:
                existing = conn.execute(text("""
                    SELECT fingerprint FROM vision_review_operations
                    WHERE run_id=:id AND owner_id=:owner AND operation_id=:op
                """), params).scalar_one_or_none()
                if existing is not None:
                    if existing != fingerprint:
                        raise HTTPException(409, "操作标识与内容不一致")
                    return {"outcome":"discarded"}
            has_formal = formal_draft_column(conn)
            if not has_formal and body.base_revision_id is not None:
                raise HTTPException(409,"草稿已变化")
            compare = "AND base_revision_id IS NOT DISTINCT FROM :formal" if has_formal else ""
            row = conn.execute(text(f"DELETE FROM vision_review_drafts d WHERE run_id=:run AND owner_id=:owner AND record_id=:record AND base_token=:base AND revision=:revision AND (to_jsonb(d)->>'continuation_source_id') IS NOT DISTINCT FROM :source {compare} RETURNING revision"),{"run":run_id,"owner":user["id"],"record":record,"base":body.base,"revision":body.expected_revision,"formal":body.base_revision_id,"source":str(body.continuation_source_id) if body.continuation_source_id else None}).first()
            if not row:
                raise HTTPException(409,"草稿已变化")
            if idempotency_key:
                conn.execute(text("""
                    INSERT INTO vision_review_operations(run_id,owner_id,operation_id,fingerprint,outcome,revision)
                    VALUES(:id,:owner,:op,:fingerprint,'applied',:revision)
                """), {**params,"fingerprint":fingerprint,"revision":body.expected_revision})
        return {"outcome":"discarded"}
    except SQLAlchemyError as exc:
        raise HTTPException(503,"草稿服务暂不可用") from exc


@router.put("/research-runs/{run_id}/draft")
def put_draft(
    run_id: uuid.UUID,
    request: Request,
    body: DraftWrite,
    idempotency_key: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    require_origin(request)
    user = current(request)
    if set(body.items) != set(REFERENCES):
        raise HTTPException(422, "草稿须包含五项")
    payload = body.model_dump(exclude={"base_revision_id", "adopt_revision", "continuation_source_id"})
    if body.summary is None:
        payload.pop("summary", None)
    if "base_revision_id" in body.model_fields_set:
        payload["base_revision_id"] = (
            str(body.base_revision_id) if body.base_revision_id else None
        )
    if "adopt_revision" in body.model_fields_set:
        payload["adopt_revision"] = body.adopt_revision
    if body.continuation_source_id:
        payload["continuation_source_id"]=str(body.continuation_source_id)
    fingerprint = digest(payload)
    content = {"items": payload["items"], "note": payload["note"]}
    try:
        with request.app.state.engine.begin() as conn:
            owned_record(conn, run_id, user["id"])
            locked(conn, run_id)
            existing = (
                conn.execute(
                    text(
                        "SELECT fingerprint,outcome,revision FROM vision_review_operations WHERE run_id=:id AND owner_id=:owner AND operation_id=:op"
                    ),
                    {"id": run_id, "owner": user["id"], "op": idempotency_key},
                )
                .mappings()
                .first()
            )
            if existing:
                if existing["fingerprint"] != fingerprint:
                    raise HTTPException(409, "操作标识与内容不一致")
                outcome, revision = existing["outcome"], existing["revision"]
            else:
                record, base = owned_base(conn, run_id, user["id"])
                has_formal = formal_draft_column(conn)
                if body.base_revision_id and not has_formal:
                    raise HTTPException(503, "版本服务暂不可用")
                formal_column = (
                    "base_revision_id" if has_formal else "NULL AS base_revision_id"
                )
                prior = (
                    conn.execute(
                        text(
                            f"SELECT base_token,{formal_column},revision,content,to_jsonb(d)->>'continuation_source_id' AS continuation_source_id FROM vision_review_drafts d WHERE run_id=:id AND owner_id=:owner AND record_id=:record FOR UPDATE"
                        ),
                        {"id": run_id, "owner": user["id"], "record": record},
                    )
                    .mappings()
                    .first()
                )
                revision = prior["revision"] if prior else 0
                if body.summary is not None:
                    from .summary_sources import validate_summary
                    validate_summary(conn, user["id"], run_id, body.summary, request.app.state.generation_services)
                    if body.summary:
                        content["summary"] = body.summary
                elif prior and prior["content"].get("summary"):
                    content.update(visible_summary(conn, request.app.state.generation_services, user["id"], {"summary": prior["content"]["summary"]}))
                if (
                    body.base_revision_id
                    and not conn.execute(
                        text(
                            "SELECT id FROM vision_revisions WHERE id=:revision AND run_id=:run AND owner_id=:owner"
                        ),
                        {
                            "revision": body.base_revision_id,
                            "run": run_id,
                            "owner": user["id"],
                        },
                    ).first()
                ):
                    raise HTTPException(404, "版本不存在或无权访问")
                if (
                    (prior["continuation_source_id"] if prior else None) != payload.get("continuation_source_id")
                    or not is_current_run(conn, run_id, record, user["id"])
                    or body.base != base
                    or (prior and prior["base_token"] != base and not body.adopt_base)
                    or (
                        prior
                        and prior["base_revision_id"] != body.base_revision_id
                        and not body.adopt_revision
                    )
                    or revision != body.expected_revision
                ):
                    outcome = "conflict"
                elif (
                    prior
                    and prior["base_token"] == base
                    and prior["base_revision_id"] == body.base_revision_id
                    and prior["content"] == content
                ) or (
                    not prior
                    and body.base_revision_id is None
                    and not body.note
                    and not content.get("summary")
                    and all(
                        item.text is None
                        and item.opinion == "未复核"
                        and not item.reason
                        for item in body.items.values()
                    )
                ):
                    outcome = "unchanged"
                else:
                    revision = conn.execute(
                        text("SELECT nextval('vision_review_revision_seq')")
                    ).scalar_one()
                    formal_names = ",base_revision_id" if has_formal else ""
                    formal_values = ",:formal_base" if has_formal else ""
                    formal_update = (
                        ",base_revision_id=EXCLUDED.base_revision_id"
                        if has_formal
                        else ""
                    )
                    written = conn.execute(
                        text(
                            f"INSERT INTO vision_review_drafts(run_id,owner_id,record_id,base_token{formal_names},revision,content,updated_at,expires_at) VALUES(:id,:owner,:record,:base{formal_values},:revision,CAST(:content AS jsonb),now(),now()+interval '30 days') ON CONFLICT(run_id) DO UPDATE SET base_token=EXCLUDED.base_token{formal_update},revision=EXCLUDED.revision,content=EXCLUDED.content,updated_at=EXCLUDED.updated_at,expires_at=EXCLUDED.expires_at WHERE vision_review_drafts.owner_id=EXCLUDED.owner_id AND vision_review_drafts.record_id=EXCLUDED.record_id RETURNING revision"
                        ),
                        {
                            "id": run_id,
                            "owner": user["id"],
                            "record": record,
                            "base": base,
                            "formal_base": body.base_revision_id,
                            "revision": revision,
                            "content": canonical(content),
                        },
                    ).first()
                    if not written:
                        raise HTTPException(409, "草稿归属不一致")
                    outcome = "applied"
                conn.execute(
                    text(
                        "INSERT INTO vision_review_operations(run_id,owner_id,operation_id,fingerprint,outcome,revision) VALUES(:id,:owner,:op,:fingerprint,:outcome,:revision)"
                    ),
                    {
                        "id": run_id,
                        "owner": user["id"],
                        "op": idempotency_key,
                        "fingerprint": fingerprint,
                        "outcome": outcome,
                        "revision": revision,
                    },
                )
        return JSONResponse(
            {"outcome": outcome, "revision": revision},
            status_code=409 if outcome == "conflict" else 200,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(503, "草稿服务暂不可用") from exc
