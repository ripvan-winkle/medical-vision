"""Persistent local revision checks, fenced by attempt identity and database leases."""

import json
import uuid
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .identity import current, require_origin
from .review_drafts import digest, owned_record
from .run_contract import check_explanations

router = APIRouter(prefix="/api")
QUEUE_SECONDS = 60
LEASE_SECONDS = 10
HARD_SECONDS = 30
HEARTBEAT_SECONDS = 3
RULE_VERSION = "reference-score-check-v1"


class RetryBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_attempt_id: uuid.UUID


@contextmanager
def fencing_transaction(engine):
    # Each post-lock statement must observe a fresh PostgreSQL snapshot.
    with (
        engine.connect().execution_options(isolation_level="READ COMMITTED") as conn,
        conn.begin(),
    ):
        yield conn


def recover_expired(engine):
    with fencing_transaction(engine) as conn:
        if not conn.execute(
            text(
                "SELECT to_regclass('public.vision_check_runtime') IS NOT NULL AND to_regclass('public.vision_revision_checks') IS NOT NULL"
            )
        ).scalar_one():
            return
        candidates = (
            conn.execute(
                text(
                    "SELECT c.id FROM vision_revision_checks c LEFT JOIN vision_check_runtime t ON t.attempt_id=c.id WHERE (c.status='queued' AND c.created_at + make_interval(secs => :queue) <= clock_timestamp()) OR (c.status='running' AND (t.lease_until <= clock_timestamp() OR t.hard_deadline <= clock_timestamp())) ORDER BY c.created_at,c.id LIMIT 64 FOR UPDATE OF c SKIP LOCKED"
                ),
                {"queue": QUEUE_SECONDS},
            )
            .scalars()
            .all()
        )
        for attempt_id in candidates:
            conn.execute(
                text(
                    "UPDATE vision_revision_checks c SET status='interrupted' WHERE c.id=:id AND ((c.status='queued' AND c.created_at + make_interval(secs => :queue) <= clock_timestamp()) OR (c.status='running' AND EXISTS (SELECT 1 FROM vision_check_runtime t WHERE t.attempt_id=c.id AND (t.lease_until <= clock_timestamp() OR t.hard_deadline <= clock_timestamp()))))"
                ),
                {"id": attempt_id, "queue": QUEUE_SECONDS},
            )


def claim(engine):
    token = uuid.uuid4()
    with fencing_transaction(engine) as conn:
        if not conn.execute(
            text(
                "SELECT to_regclass('public.vision_check_runtime') IS NOT NULL AND to_regclass('public.vision_revision_checks') IS NOT NULL"
            )
        ).scalar_one():
            return None
        row = (
            conn.execute(
                text(
                    "SELECT c.id,c.revision_id,c.content_digest,c.source_digest,c.rule_version FROM vision_revision_checks c JOIN vision_revisions r ON r.id=c.revision_id AND r.run_id=c.run_id JOIN vision_research_evidence e ON e.run_id=r.run_id WHERE c.status='queued' AND c.created_at + make_interval(secs => :queue) > clock_timestamp() AND c.content_digest=r.content_digest AND c.source_digest=r.source_digest AND c.rule_version=:rule AND r.source_snapshot->'evidence'=e.items AND EXISTS (SELECT 1 FROM vision_check_heads h WHERE h.revision_id=c.revision_id AND h.attempt_id=c.id) ORDER BY c.created_at,c.id FOR UPDATE OF c SKIP LOCKED LIMIT 1"
                ),
                {"queue": QUEUE_SECONDS, "rule": RULE_VERSION},
            )
            .mappings()
            .first()
        )
        if not row:
            return None
        claimed = conn.execute(
            text(
                "UPDATE vision_revision_checks c SET status='running' WHERE c.id=:id AND c.status='queued' AND c.created_at + make_interval(secs => :queue) > clock_timestamp() AND c.rule_version=:rule AND EXISTS (SELECT 1 FROM vision_check_heads h WHERE h.revision_id=c.revision_id AND h.attempt_id=c.id) AND EXISTS (SELECT 1 FROM vision_revisions r JOIN vision_research_evidence e ON e.run_id=r.run_id WHERE r.id=c.revision_id AND r.run_id=c.run_id AND r.content_digest=c.content_digest AND r.source_digest=c.source_digest AND r.source_snapshot->'evidence'=e.items) RETURNING c.id"
            ),
            {"id": row["id"], "queue": QUEUE_SECONDS, "rule": RULE_VERSION},
        ).first()
        if not claimed:
            return None
        conn.execute(
            text(
                "INSERT INTO vision_check_runtime(attempt_id,execution_token,started_at,lease_until,hard_deadline) VALUES(:id,:token,clock_timestamp(),clock_timestamp()+make_interval(secs => :lease),clock_timestamp()+make_interval(secs => :hard))"
            ),
            {
                "id": row["id"],
                "token": token,
                "lease": LEASE_SECONDS,
                "hard": HARD_SECONDS,
            },
        )
        return {
            "id": row["id"],
            "revision": row["revision_id"],
            "content": row["content_digest"],
            "source": row["source_digest"],
            "rule": row["rule_version"],
            "token": token,
        }


FENCE = """c.id=:id AND c.revision_id=:revision AND c.content_digest=:content AND c.source_digest=:source AND c.rule_version=:rule AND c.rule_version='reference-score-check-v1' AND c.status='running' AND EXISTS (SELECT 1 FROM vision_check_heads h WHERE h.revision_id=c.revision_id AND h.attempt_id=c.id) AND EXISTS (SELECT 1 FROM vision_revisions r JOIN vision_research_evidence e ON e.run_id=r.run_id WHERE r.id=c.revision_id AND r.run_id=c.run_id AND r.content_digest=c.content_digest AND r.source_digest=c.source_digest AND r.source_snapshot->'evidence'=e.items) AND EXISTS (SELECT 1 FROM vision_check_runtime t WHERE t.attempt_id=c.id AND t.execution_token=:token AND t.lease_until>clock_timestamp() AND t.hard_deadline>clock_timestamp())"""


def renew(engine, work):
    with fencing_transaction(engine) as conn:
        row = conn.execute(
            text("SELECT id FROM vision_revision_checks WHERE id=:id FOR UPDATE"), work
        ).first()
        if not row:
            return False
        updated = conn.execute(
            text(
                f"UPDATE vision_check_runtime t SET lease_until=LEAST(t.hard_deadline,clock_timestamp()+make_interval(secs => :lease)) WHERE t.attempt_id=:id AND EXISTS (SELECT 1 FROM vision_revision_checks c WHERE {FENCE}) RETURNING t.attempt_id"
            ),
            {**work, "lease": LEASE_SECONDS},
        ).first()
        return bool(updated)


def complete(engine, work, *, issues=None, error=None):
    if (issues is None) == (error is None):
        raise ValueError("exactly one result or error required")
    with fencing_transaction(engine) as conn:
        locked = conn.execute(
            text("SELECT id FROM vision_revision_checks WHERE id=:id FOR UPDATE"), work
        ).first()
        if not locked:
            return False
        changed = conn.execute(
            text(
                f"UPDATE vision_revision_checks c SET status=:status WHERE {FENCE} RETURNING c.id"
            ),
            {**work, "status": "completed" if error is None else "failed"},
        ).first()
        if not changed:
            return False
        conn.execute(
            text(
                "UPDATE vision_check_runtime SET result=CAST(:result AS jsonb),error_code=:error,finished_at=clock_timestamp() WHERE attempt_id=:id AND execution_token=:token"
            ),
            {
                **work,
                "result": json.dumps({"issues": issues}, ensure_ascii=False)
                if issues is not None
                else None,
                "error": error,
            },
        )
        return True


def check_work(engine, work):
    with engine.connect() as conn:
        row = (
            conn.execute(
                text(
                    "SELECT r.run_id,r.content,r.content_digest,r.source_digest,r.source_snapshot,e.items AS evidence FROM vision_revisions r JOIN vision_research_evidence e ON e.run_id=r.run_id WHERE r.id=:revision"
                ),
                work,
            )
            .mappings()
            .one()
        )
    snapshot, content = row["source_snapshot"], row["content"]
    evidence, originals = snapshot["evidence"], snapshot["explanation"]["items"]
    if (
        work["rule"] != RULE_VERSION
        or work["content"] != row["content_digest"]
        or work["source"] != row["source_digest"]
        or digest(content) != row["content_digest"]
        or evidence != row["evidence"]
        or digest(
            {"run_id": str(row["run_id"]), "evidence": evidence, "originals": originals}
        )
        != row["source_digest"]
    ):
        raise ValueError("snapshot mismatch")
    review_items = content.get("review_bindings", content["items"])
    explanations = [{**item, "text": review_items[item["reference"]]["text"]} for item in evidence]
    return check_explanations(evidence, explanations)


def view_check(conn, run_id, revision_id):
    row = (
        conn.execute(
            text(
                "SELECT c.id,c.attempt,c.status,c.rule_version,c.created_at,t.finished_at,t.result,t.error_code FROM vision_check_heads h JOIN vision_revision_checks c ON c.id=h.attempt_id AND c.revision_id=h.revision_id LEFT JOIN vision_check_runtime t ON t.attempt_id=c.id WHERE c.run_id=:run AND c.revision_id=:revision"
            ),
            {"run": run_id, "revision": revision_id},
        )
        .mappings()
        .first()
    )
    if not row:
        return None
    result = dict(row)
    result["id"] = str(result["id"])
    return result


def owned_revision(conn, run_id, revision_id, owner):
    row = conn.execute(
        text(
            "SELECT id FROM vision_revisions WHERE id=:revision AND run_id=:run AND owner_id=:owner"
        ),
        {"revision": revision_id, "run": run_id, "owner": owner},
    ).first()
    if not row:
        raise HTTPException(404, "版本不存在或无权访问")


@router.get("/research-runs/{run_id}/revisions/{revision_id}/check")
def get_check(run_id: uuid.UUID, revision_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            owned_record(conn, run_id, user["id"])
            owned_revision(conn, run_id, revision_id, user["id"])
            return {"check": view_check(conn, run_id, revision_id)}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "版本检查暂不可用") from exc


@router.get("/research-runs/{run_id}/check-operations/{operation_id}")
def get_retry_operation(run_id: uuid.UUID, operation_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            owned_record(conn, run_id, user["id"])
            row = (
                conn.execute(
                    text(
                        "SELECT revision_id,attempt_id FROM vision_check_operations WHERE run_id=:run AND owner_id=:owner AND operation_id=:op"
                    ),
                    {"run": run_id, "owner": user["id"], "op": operation_id},
                )
                .mappings()
                .first()
            )
            return (
                {
                    "lookup": "resolved",
                    "revision_id": str(row["revision_id"]),
                    "attempt_id": str(row["attempt_id"]),
                    "status": "queued",
                }
                if row
                else {"lookup": "unknown"}
            )
    except SQLAlchemyError as exc:
        raise HTTPException(503, "版本检查暂不可用") from exc


@router.post(
    "/research-runs/{run_id}/revisions/{revision_id}/check-attempts", status_code=202
)
def retry_check(
    run_id: uuid.UUID,
    revision_id: uuid.UUID,
    body: RetryBody,
    request: Request,
    idempotency_key: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    require_origin(request)
    user = current(request)
    try:
        with fencing_transaction(request.app.state.engine) as conn:
            owned_record(conn, run_id, user["id"])
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {"key": "revision:" + str(run_id)},
            )
            owned_revision(conn, run_id, revision_id, user["id"])
            prior = (
                conn.execute(
                    text(
                        "SELECT revision_id,expected_attempt_id,attempt_id FROM vision_check_operations WHERE run_id=:run AND owner_id=:owner AND operation_id=:op"
                    ),
                    {"run": run_id, "owner": user["id"], "op": idempotency_key},
                )
                .mappings()
                .first()
            )
            if prior:
                if (
                    prior["revision_id"] != revision_id
                    or prior["expected_attempt_id"] != body.expected_attempt_id
                ):
                    raise HTTPException(409, "操作标识与内容不一致")
                return {"attempt_id": str(prior["attempt_id"]), "status": "queued"}
            head = conn.execute(
                text(
                    "SELECT id FROM vision_revisions WHERE run_id=:run ORDER BY number DESC LIMIT 1"
                ),
                {"run": run_id},
            ).scalar_one()
            attempt = (
                conn.execute(
                    text(
                        "SELECT c.id,c.attempt,c.status,c.content_digest,c.source_digest,c.rule_version FROM vision_check_heads h JOIN vision_revision_checks c ON c.id=h.attempt_id AND c.revision_id=h.revision_id WHERE h.revision_id=:revision FOR UPDATE OF h,c"
                    ),
                    {"revision": revision_id},
                )
                .mappings()
                .first()
            )
            if (
                head != revision_id
                or not attempt
                or attempt["id"] != body.expected_attempt_id
                or attempt["status"] not in ("failed", "interrupted")
            ):
                raise HTTPException(409, "版本或检查尝试已变化")
            new = uuid.uuid4()
            conn.execute(
                text(
                    "INSERT INTO vision_revision_checks(id,run_id,revision_id,attempt,content_digest,source_digest,rule_version,status) VALUES(:id,:run,:revision,:number,:content,:source,:rule,'queued')"
                ),
                {
                    "id": new,
                    "run": run_id,
                    "revision": revision_id,
                    "number": attempt["attempt"] + 1,
                    "content": attempt["content_digest"],
                    "source": attempt["source_digest"],
                    "rule": attempt["rule_version"],
                },
            )
            conn.execute(
                text(
                    "UPDATE vision_check_heads SET attempt_id=:new WHERE revision_id=:revision AND attempt_id=:expected"
                ),
                {
                    "new": new,
                    "revision": revision_id,
                    "expected": body.expected_attempt_id,
                },
            )
            conn.execute(
                text(
                    "INSERT INTO vision_check_operations(run_id,owner_id,operation_id,revision_id,expected_attempt_id,attempt_id) VALUES(:run,:owner,:op,:revision,:expected,:attempt)"
                ),
                {
                    "run": run_id,
                    "owner": user["id"],
                    "op": idempotency_key,
                    "revision": revision_id,
                    "expected": body.expected_attempt_id,
                    "attempt": new,
                },
            )
        return {"attempt_id": str(new), "status": "queued"}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "版本检查暂不可用") from exc
