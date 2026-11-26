"""Explicit, replayable selection of an earlier revision as a working draft."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .daily_knowledge_access import visible_summary
from .identity import current, require_origin
from .review_drafts import (
    canonical,
    digest,
    is_current_run,
    locked,
    owned_base,
    owned_record,
)

router = APIRouter(prefix="/api/research-runs/{run_id}")


class ContinueBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_revision_id: uuid.UUID
    expected_revision: int = Field(ge=0, strict=True)
    replace: bool = False


def read_receipt(conn, run_id, owner, key):
    return (
        conn.execute(
            text("""
        SELECT fingerprint,receipt FROM vision_continuation_operations
        WHERE run_id=:run AND owner_id=:owner AND operation_id=:key
    """),
            {"run": run_id, "owner": owner, "key": key},
        )
        .mappings()
        .first()
    )


@router.get("/continuation-operations/{operation_id}")
def lookup(run_id: uuid.UUID, operation_id: uuid.UUID, request: Request):
    owner = current(request)["id"]
    try:
        with request.app.state.engine.connect() as conn:
            owned_record(conn, run_id, owner)
            receipt = read_receipt(conn, run_id, owner, operation_id)
            return (
                {"lookup": "resolved", "receipt": receipt["receipt"]}
                if receipt
                else {"lookup": "missing"}
            )
    except SQLAlchemyError as exc:
        raise HTTPException(503, "续编服务暂不可用") from exc


@router.post("/continuation-draft")
def create_draft(
    run_id: uuid.UUID,
    request: Request,
    body: ContinueBody,
    key: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    require_origin(request)
    owner = current(request)["id"]
    fingerprint = digest(body.model_dump(mode="json"))
    try:
        with request.app.state.engine.begin() as conn:
            record = owned_record(conn, run_id, owner)
            # Mirror formal save's revision -> draft locking order.
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {"key": "revision:" + str(run_id)},
            )
            locked(conn, run_id)
            prior = read_receipt(conn, run_id, owner, key)
            if prior:
                if prior["fingerprint"] != fingerprint:
                    raise HTTPException(409, "操作标识与内容不一致")
                return prior["receipt"]
            if not is_current_run(conn, run_id, record, owner):
                raise HTTPException(409, "当前运行已变化")
            _, base = owned_base(conn, run_id, owner)
            rows = (
                conn.execute(
                    text("""
                SELECT id,number,source_digest,content FROM vision_revisions
                WHERE run_id=:run AND record_id=:record AND owner_id=:owner
                  AND (id=:source OR number=(SELECT max(number) FROM vision_revisions WHERE run_id=:run))
                ORDER BY number DESC
            """),
                    {
                        "run": run_id,
                        "record": record,
                        "owner": owner,
                        "source": body.source_revision_id,
                    },
                )
                .mappings()
                .all()
            )
            source = next(
                (row for row in rows if row["id"] == body.source_revision_id), None
            )
            if not source:
                raise HTTPException(404, "来源版本不存在或无权访问")
            head = rows[0]
            if (
                source["id"] == head["id"]
                or source["source_digest"] != base
                or head["source_digest"] != base
            ):
                raise HTTPException(409, "来源不是可续编的旧版或证据基准已变化")
            old = conn.execute(
                text("""
                SELECT revision FROM vision_review_drafts WHERE run_id=:run AND owner_id=:owner
            """),
                {"run": run_id, "owner": owner},
            ).scalar_one_or_none()
            if (old or 0) != body.expected_revision or bool(old) != body.replace:
                raise HTTPException(409, "草稿已变化，请重新核对后选择")
            content = {
                key: value
                for key, value in visible_summary(conn, request.app.state.generation_services, owner, source["content"]).items()
                if key in {"items", "note", "summary"}
            }
            revision = conn.execute(
                text("""
                INSERT INTO vision_review_drafts(run_id,owner_id,record_id,base_token,base_revision_id,
                    continuation_source_id,revision,content,updated_at,expires_at)
                VALUES(:run,:owner,:record,:base,:head,:source,nextval('vision_review_revision_seq'),CAST(:content AS jsonb),now(),now()+interval '30 days')
                ON CONFLICT (run_id) DO UPDATE SET base_token=EXCLUDED.base_token,base_revision_id=EXCLUDED.base_revision_id,
                    continuation_source_id=EXCLUDED.continuation_source_id,revision=EXCLUDED.revision,content=EXCLUDED.content,
                    updated_at=EXCLUDED.updated_at,expires_at=EXCLUDED.expires_at
                WHERE vision_review_drafts.owner_id=EXCLUDED.owner_id AND vision_review_drafts.record_id=EXCLUDED.record_id
                RETURNING revision
            """),
                {
                    "run": run_id,
                    "owner": owner,
                    "record": record,
                    "base": base,
                    "head": head["id"],
                    "source": source["id"],
                    "content": canonical(content),
                },
            ).scalar_one()
            receipt = {
                "outcome": "created",
                "revision": revision,
                "source_revision_id": str(source["id"]),
                "source_number": source["number"],
                "base_revision_id": str(head["id"]),
                "base_number": head["number"],
            }
            conn.execute(
                text("""
                INSERT INTO vision_continuation_operations(run_id,owner_id,operation_id,fingerprint,receipt)
                VALUES(:run,:owner,:key,:fingerprint,CAST(:receipt AS jsonb))
            """),
                {
                    "run": run_id,
                    "owner": owner,
                    "key": key,
                    "fingerprint": fingerprint,
                    "receipt": canonical(receipt),
                },
            )
            return receipt
    except SQLAlchemyError as exc:
        raise HTTPException(503, "续编服务暂不可用") from exc
