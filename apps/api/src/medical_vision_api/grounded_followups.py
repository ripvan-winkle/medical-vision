"""Opt-in, manifest-approved ordinary-page trials. Default is local-only."""

import hashlib
import json
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from . import v27_batch
from .followups import context
from .identity import current, require_origin
from .sample_learning import for_sample_input
from .v19_grounded_contract import (
    CASES,
    SOURCE_CLARIFICATIONS,
    ContractError,
    build_payload,
    case_for_question,
)
from .v19_grounded_contract import digest as payload_digest
from .v19_grounded_service import (
    GroundedError,
    authorized_digest,
    authorized_recovery,
    request_digest,
    send,
)
from .v27_answer_guidance import instructions

router = APIRouter(prefix="/api")
CONTRACT = "vision-v19-grounded-followup-v4"


class PreviewBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base: str
    body_key: str
    question: str = Field(min_length=1, max_length=500)
    schema_repair_source_id: uuid.UUID | None = None
    batch_id: uuid.UUID | None = None


class Submit(PreviewBody):
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


def prepare(conn, run, owner, base, question, schema_repair_source_id=None, *, batch_id=None):
    if batch_id and (base != "machine" or schema_repair_source_id is not None):
        raise HTTPException(422, "当前批次仅接受机器原稿和冻结问法")
    if base.startswith("draft:"):
        raise HTTPException(422, "草稿正文仅用于本地追问")
    scope = context(conn, run, owner, base)
    raw = scope["source_snapshot"]
    sample = (
        for_sample_input(raw.get("source_kind"), raw.get("input_sha256"))
        if raw.get("is_synthetic") is False
        else None
    )
    if not sample:
        raise HTTPException(422, "本输入没有获准的真实问答测试资料，请使用本地追问")
    previous = None
    source_quality = None
    prior = None
    case = None
    if batch_id:
        try:
            case = case_for_question(question)
        except ContractError:
            raise HTTPException(422, "当前批次只接受冻结问法") from None
    if case == v27_batch.SECOND:
        prior = v27_batch.approved_first(conn, batch_id, owner, run, scope["key"])
    elif batch_id is None and question == CASES[v27_batch.SECOND]["question"]:
        # Legacy approvals retain their previous scope. V27 entries stay in their batch.
        prior = (
            conn.execute(
                text("""
                    SELECT question,response FROM (
                        SELECT question,response,owner_id,run_id,body_key,status,created_at,contract_version
                        FROM vision_grounded_followups WHERE NOT jsonb_exists(source_snapshot,'v27_batch')
                        UNION ALL
                        SELECT question,response,owner_id,run_id,body_key,status,created_at,contract_version
                        FROM vision_grounded_recovery_deliveries
                        UNION ALL
                        SELECT question,response,owner_id,run_id,body_key,status,created_at,contract_version
                        FROM vision_grounded_diagnostic_deliveries
                    ) all_attempts WHERE owner_id=:owner AND run_id=:run AND body_key=:key
                      AND status='approved' AND contract_version=:contract AND question=:question
                    ORDER BY created_at LIMIT 1
                """),
                {
                    "owner": owner, "run": run, "key": scope["key"],
                    "question": CASES["V19-N01"]["question"], "contract": CONTRACT,
                },
            )
            .mappings()
            .first()
        )
    if question == CASES["V19-N02"]["question"] and not prior:
        raise HTTPException(422, "第二轮须等待同一正文首问的独立审核")
    if prior and question == CASES["V19-N02"]["question"]:
        previous = {
            "question": prior["question"],
            "text": prior["response"]["text"],
            "references": prior["response"]["references"],
            "approved": True,
        }
    try:
        # The contract itself only uses previous for the designated second turn.
        payload = build_payload(
            question,
            scope["evidence"],
            sample,
            model_version=scope["model"],
            previous=previous,
            source_clarification=case in SOURCE_CLARIFICATIONS,
        )
        digest = request_digest(payload, v27=True) if batch_id else request_digest(payload)
        if batch_id is None and schema_repair_source_id is None and question == CASES["V19-N02"]["question"]:
            from .v19_quality_registration import (
                SOURCE_CLARIFICATION_PROOF,
                registration,
            )

            proposed = registration(
                SOURCE_CLARIFICATION_PROOF["private_request_digest"]
            )
            if (
                proposed
                and proposed.get("mode") == "source_clarification_ordinary_reuse"
            ):
                clarified = build_payload(
                    question,
                    scope["evidence"],
                    sample,
                    model_version=scope["model"],
                    previous=previous,
                    source_clarification=True,
                )
                clarified_digest = request_digest(clarified)
                clarified_quality = quality_registration(
                    conn,
                    owner,
                    run,
                    scope["key"],
                    clarified_digest,
                    {"payload": clarified},
                )
                if clarified_quality:
                    payload, digest = clarified, clarified_digest
                    source_quality = clarified_quality
        repair_source = None
        if schema_repair_source_id is not None:
            from .v19_schema_repair import verify_source

            repair_source = verify_source(
                conn,
                schema_repair_source_id,
                owner,
                run,
                scope["key"],
                question,
                payload,
                digest,
            )
            payload = build_payload(
                question,
                scope["evidence"],
                sample,
                model_version=scope["model"],
                previous=previous,
                schema_repair=True,
            )
            digest = request_digest(payload)
    except (ValueError, TypeError, KeyError):
        raise HTTPException(
            422, "此问题或依据尚未通过出站预检，请使用本地追问"
        ) from None
    try:
        raw_sources = (
            Path(__file__).with_name("v19_knowledge_sources.json").read_bytes()
        )
        if (
            hashlib.sha256(raw_sources).hexdigest()
            != "e10ef7aee0b372b874ba08eb778081cc4b9802da965cdfeb7b45f87962e95618"
        ):
            raise ValueError("source version changed")
        frozen_sources = json.loads(raw_sources)["entries"]
        knowledge_sources = []
        for sent in payload["knowledge"]:
            entries = [
                entry
                for entry in frozen_sources
                if entry["knowledge_id"] == sent["reference"]
                and entry["excerpt"]["text"] == sent["excerpt"]
            ]
            if len(entries) != 1:
                raise ValueError("exact passage not reviewed")
            knowledge_sources.append(entries[0])
    except (OSError, ValueError, KeyError, TypeError):
        raise HTTPException(503, "精确知识原文的出处版本暂不可核对") from None
    batch = None
    if batch_id:
        batch = {
            "batch_id": batch_id, "case": case, "owner_id": str(owner), "run_id": str(run),
            "body_key": scope["key"], "request_digest": digest, "payload_digest": payload_digest(payload),
        }
        if case == v27_batch.SECOND:
            batch.update(first_attempt_id=str(prior["id"]), first_response_digest=prior["response_digest"])
    return (
        scope,
        {
            "payload": payload,
            "sample": sample,
            "knowledge_sources": knowledge_sources,
            **({"schema_repair_source": repair_source} if repair_source else {}),
            **({"quality_fix": source_quality} if source_quality else {}),
            **({"v27_batch": batch} if batch else {}),
        },
        digest,
    )


def view(row):
    result = {
        "id": str(row["id"]),
        "question": row["question"],
        "status": row["status"],
        "error_code": row["error_code"],
        "source": "qwen_trial",
        "created_at": row["created_at"].isoformat(),
    }
    from .v19_safe_check import project

    safe_check = project(row)
    if safe_check is not None:
        result["safe_check"] = safe_check
    if row["source_snapshot"].get("schema_repair"):
        result["schema_repair"] = {
            k: v
            for k, v in row["source_snapshot"]["schema_repair"].items()
            if k in ("batch_id", "source_attempt_id", "case", "purpose")
        }
    if row["source_snapshot"].get("quality_fix"):
        result["quality_fix"] = {
            k: v
            for k, v in row["source_snapshot"]["quality_fix"].items()
            if k
            in (
                "contract",
                "batch_id",
                "source_rejected_delivery_id",
                "purpose",
                "case",
            )
        }
    if batch := row["source_snapshot"].get("v27_batch"):
        result["v27_batch"] = {key: batch[key] for key in ("batch_id", "case", "request_digest")}
    if row.get("supersedes_attempt_id"):
        result.update(
            supersedes_attempt_id=str(row["supersedes_attempt_id"]),
            recovery_batch_id=str(row["recovery_batch_id"]),
        )
    if row.get("source_completed_delivery_id"):
        result.update(
            source_completed_delivery_id=str(row["source_completed_delivery_id"]),
            diagnostic_batch_id=str(row["diagnostic_batch_id"]),
        )
    if row["status"] == "approved":
        result.update(
            answer=row["response"],
            sources={
                **row["source_snapshot"]["payload"],
                "sample_details": row["source_snapshot"]["sample"],
                "knowledge_sources": row["source_snapshot"]["knowledge_sources"],
            },
        )
    return result


@router.get("/research-runs/{run_id}/grounded-followups")
def read(run_id: uuid.UUID, request: Request, base: str = "machine"):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            scope = context(conn, run_id, user["id"], base)
            rows = (
                conn.execute(
                    text(
                        "SELECT * FROM vision_grounded_followups WHERE owner_id=:owner AND run_id=:run AND body_key=:key ORDER BY created_at,id"
                    ),
                    {"owner": user["id"], "run": run_id, "key": scope["key"]},
                )
                .mappings()
                .all()
            )
            recovered = (
                conn.execute(
                    text(
                        "SELECT * FROM vision_grounded_recovery_deliveries WHERE owner_id=:owner AND run_id=:run AND body_key=:key ORDER BY created_at,id"
                    ),
                    {"owner": user["id"], "run": run_id, "key": scope["key"]},
                )
                .mappings()
                .all()
            )
            diagnostic = (
                conn.execute(
                    text(
                        "SELECT * FROM vision_grounded_diagnostic_deliveries WHERE owner_id=:owner AND run_id=:run AND body_key=:key ORDER BY created_at,id"
                    ),
                    {"owner": user["id"], "run": run_id, "key": scope["key"]},
                )
                .mappings()
                .all()
            )
            rows = list(rows) + list(recovered) + list(diagnostic)
        return {
            "run_id": str(run_id),
            "base": base,
            "body_key": scope["key"],
            "trials_configured": bool(
                getattr(request.app.state, "v27_batch_id", None)
                or getattr(request.app.state, "allow_v19_trials", False)
            ),
            "items": [view(r) for r in rows],
        }
    except SQLAlchemyError:
        raise HTTPException(503, "真实服务测试尚未配置；本地追问仍可用") from None


@router.post("/research-runs/{run_id}/grounded-followups/preview")
def preview(run_id: uuid.UUID, body: PreviewBody, request: Request):
    require_origin(request)
    user = current(request)
    batch_id = getattr(request.app.state, "v27_batch_id", None)
    try:
        with request.app.state.engine.connect() as conn:
            scope, sources, digest = prepare(
                conn,
                run_id,
                user["id"],
                body.base,
                body.question,
                body.schema_repair_source_id,
                batch_id=batch_id,
            )
            if batch_id and scope["key"] != body.body_key:
                raise HTTPException(409, "正文身份已变化")
            if batch_id:
                batch = sources["v27_batch"]
                taken = v27_batch.claimed(conn, batch_id, batch["case"]) is not None
                held = not taken and v27_batch.wire_held(conn, digest)
                guidance = instructions(batch["case"], sources["payload"])
                return {
                    "request_digest": digest, "body_key": scope["key"],
                    "authorized": not (taken or held) and v27_batch.permitted(batch, sources["payload"], digest),
                    "slot_used": taken, "wire_held": held,
                    "payload": sources["payload"], "v27_batch": batch, "source": "local_preflight_only",
                    **({"output_guidance": guidance} if guidance else {}),
                }
            diagnostic = diagnostic_preview(
                conn, user["id"], run_id, scope["key"], digest, sources
            )
            recovery = recovery_preview(
                conn, user["id"], run_id, scope["key"], digest, sources
            )
            from .v19_schema_repair import bound_registration

            repair = (
                bound_registration(user["id"], run_id, scope["key"], digest, sources)
                if body.schema_repair_source_id
                else None
            )
            quality = (
                None
                if body.schema_repair_source_id
                else quality_registration(
                    conn, user["id"], run_id, scope["key"], digest, sources
                )
            )
        if not getattr(request.app.state, "allow_v19_trials", False):
            for pending in (diagnostic, recovery):
                if pending:
                    pending["authorized"] = False
        if scope["key"] != body.body_key:
            raise HTTPException(409, "正文身份已变化")
        return {
            "recovery": recovery,
            "diagnostic_retest": diagnostic,
            "quality_fix": quality,
            "schema_repair": repair,
            "request_digest": digest,
            "authorized": bool(quality or repair)
            and getattr(request.app.state, "allow_v19_trials", False)
            and authorized_digest(digest),
            "payload": sources["payload"],
            "body_key": scope["key"],
            "source": "local_preflight_only",
        }
    except SQLAlchemyError:
        raise HTTPException(503, "真实服务测试尚未配置") from None


def complete(engine, attempt, payload, recovery=None, diagnostic_retest=None, *, batch=None):
    if sum(binding is not None for binding in (recovery, diagnostic_retest, batch)) > 1:
        raise ValueError("exclusive delivery kind required")
    table = (
        "vision_grounded_recovery_deliveries"
        if recovery
        else "vision_grounded_followups"
    )
    if diagnostic_retest is not None:
        table = "vision_grounded_diagnostic_deliveries"
    private_evidence = None
    try:
        sent = (
            send(payload, v27_binding=batch)
            if batch is not None
            else send(payload, diagnostic_retest=diagnostic_retest)
            if diagnostic_retest is not None
            else send(payload, recovery=recovery)
            if recovery
            else send(payload)
        )
        if len(sent) == 3:
            response, http_status, private_evidence = sent
        else:
            response, http_status = sent
        canonical = json.dumps(
            response, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        values = {
            "status": "pending_review",
            "response": canonical,
            "digest": hashlib.sha256(canonical.encode()).hexdigest(),
            "error": None,
            "http": http_status,
        }
    except GroundedError as exc:
        private_evidence = exc.private_evidence
        values = {
            "status": "unknown" if exc.code == "unknown" else "failed",
            "response": None,
            "digest": None,
            "error": exc.code + (":" + exc.diagnostic if exc.diagnostic else ""),
            "http": exc.status,
        }
    except Exception:  # noqa: BLE001 - persist unknown, never leak or automatically retry
        # Unknown exceptions after claim must never make the request retryable.
        values = {
            "status": "unknown",
            "response": None,
            "digest": None,
            "error": "unknown",
            "http": None,
        }
    try:
        with engine.begin() as conn:
            if private_evidence:
                conn.execute(
                    text(
                        "INSERT INTO vision_grounded_private_diagnostics(attempt_id,attempt_kind,diagnostic,provider_http) VALUES(:id,:kind,CAST(:diagnostic AS jsonb),:http) ON CONFLICT DO NOTHING"
                    ),
                    {
                        "id": attempt,
                        "kind": "diagnostic"
                        if diagnostic_retest is not None
                        else "recovery"
                        if recovery
                        else "ordinary",
                        "diagnostic": json.dumps(private_evidence),
                        "http": values["http"],
                    },
                )
            conn.execute(
                text(
                    f"UPDATE {table} SET status=:status,response=CAST(:response AS jsonb),response_digest=:digest,error_code=:error,provider_http=:http,finished_at=now() WHERE id=:id AND status='inflight'"
                ),
                {**values, "id": attempt},
            )
    except SQLAlchemyError:
        pass  # Persistent inflight is intentionally not automatically resent.


@router.post("/research-runs/{run_id}/grounded-followups", status_code=202)
def submit(
    run_id: uuid.UUID,
    body: Submit,
    request: Request,
    background: BackgroundTasks,
    operation: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    batch_id = getattr(request.app.state, "v27_batch_id", None)
    if not batch_id and not getattr(request.app.state, "allow_v19_trials", False):
        raise HTTPException(403, "本运行环境未开放真实问答试验")
    if (str(body.batch_id) if body.batch_id else None) != batch_id:
        raise HTTPException(409, "当前批次已变化，请重新预检")
    require_origin(request)
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            scope, sources, digest = prepare(
                conn,
                run_id,
                user["id"],
                body.base,
                body.question,
                body.schema_repair_source_id,
                batch_id=batch_id,
            )
            if scope["key"] != body.body_key:
                raise HTTPException(409, "正文身份已变化")
            if body.request_digest != digest:
                raise HTTPException(409, "预检内容已变化，请重新预检")
            # Authorization is checked before any claim or data write.
            batch = sources.get("v27_batch")
            repair = quality = None
            if batch:
                if not v27_batch.permitted(batch, sources["payload"], digest):
                    raise HTTPException(403, "当前批次未许可这一精确请求；本地追问仍可用")
                conn.execute(
                    text("SELECT pg_advisory_xact_lock(hashtextextended(:slot,0))"),
                    {"slot": f"v27:{batch_id}:{batch['case']}"},
                )
                claim = v27_batch.claimed(conn, batch_id, batch["case"])
                if claim and claim["source_snapshot"]["v27_batch"] != batch:
                    raise HTTPException(409, "本题在此批次已有记录，不会重复发送")
            else:
                from .v19_schema_repair import bound_registration

                if body.schema_repair_source_id:
                    repair = bound_registration(user["id"], run_id, scope["key"], digest, sources)
                else:
                    quality = quality_registration(conn, user["id"], run_id, scope["key"], digest, sources)
                if not (quality or repair) or not authorized_digest(digest):
                    raise HTTPException(403, "此请求尚未获出站放行；请使用本地追问")
            if repair:
                from .v19_schema_repair import lock_source

                lock_source(conn, repair)
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:digest,0))"),
                {"digest": digest},
            )
            claim_digest = v27_batch.claim_digest(batch) if batch else digest
            matches = (
                conn.execute(
                    text(
                        "SELECT * FROM vision_grounded_followups WHERE request_digest=:digest OR (owner_id=:owner AND operation_id=:op)"
                    ),
                    {"digest": claim_digest, "owner": user["id"], "op": operation},
                )
                .mappings()
                .all()
            )
            if batch and len(matches) > 1:
                raise HTTPException(409, "请求身份冲突，不会重复发送")
            prior = matches[0] if matches else None
            if prior:
                if (
                    prior["owner_id"] != user["id"]
                    or prior["run_id"] != run_id
                    or prior["body_key"] != scope["key"]
                    or prior["request_digest"] != claim_digest
                    or prior["source_snapshot"].get("v27_batch") != batch
                ):
                    raise HTTPException(409, "此请求已登记或操作身份冲突，不会重复发送")
                return {
                    "id": str(prior["id"]),
                    "created": False,
                    "status": prior["status"],
                }
            if batch and v27_batch.wire_held(conn, digest):
                raise HTTPException(409, "同一请求仍在处理、待审或结果未知，不会重复发送")
            if repair:
                from .v19_schema_repair import ensure_unused

                ensure_unused(conn, repair)
                sources = {**sources, "schema_repair": repair}
            elif quality:
                sources = {**sources, "quality_fix": quality}
            attempt = uuid.uuid4()
            conn.execute(
                text(
                    "INSERT INTO vision_grounded_followups(id,owner_id,run_id,body_key,operation_id,question,contract_version,request_digest,source_snapshot,status) VALUES(:id,:owner,:run,:key,:op,:question,:contract,:digest,CAST(:snapshot AS jsonb),'inflight')"
                ),
                {
                    "id": attempt,
                    "owner": user["id"],
                    "run": run_id,
                    "key": scope["key"],
                    "op": operation,
                    "question": body.question,
                    "contract": CONTRACT,
                    "digest": claim_digest,
                    "snapshot": json.dumps(sources, ensure_ascii=False),
                },
            )
        background.add_task(complete, request.app.state.engine, attempt, sources["payload"], batch=batch)
        return {"id": str(attempt), "created": True, "status": "inflight"}
    except IntegrityError:
        raise HTTPException(409, "此请求已登记，不会重复发送") from None
    except SQLAlchemyError:
        raise HTTPException(
            503, "真实服务测试暂不可用；未知结果请先重新读取，不要重发"
        ) from None


def snapshot_digest(sources):
    return hashlib.sha256(
        json.dumps(
            sources, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def permit_binding(permit):
    return {
        "permit_id": str(permit["id"]),
        "batch_id": str(permit["batch_id"]),
        "supersedes_attempt_id": str(permit["supersedes_attempt_id"]),
        "source_snapshot_digest": permit["source_snapshot_digest"],
    }


def recovery_preview(conn, owner, run, body_key, digest, sources):
    permit = (
        conn.execute(
            text(
                "SELECT p.* FROM vision_grounded_recovery_permits p JOIN vision_grounded_followups a ON a.id=p.supersedes_attempt_id WHERE a.owner_id=:owner AND a.run_id=:run AND a.body_key=:key AND a.request_digest=:digest AND a.status='unknown' AND NOT jsonb_exists(a.source_snapshot,'v27_batch')"
            ),
            {"owner": owner, "run": run, "key": body_key, "digest": digest},
        )
        .mappings()
        .first()
    )
    if not permit:
        return None
    binding = permit_binding(permit)
    return {
        **binding,
        "authorized": permit["status"] == "authorized"
        and permit["source_snapshot_digest"] == snapshot_digest(sources)
        and authorized_recovery(digest, binding),
    }


class RecoverySubmit(Submit):
    permit_id: uuid.UUID


def claim_recovery(conn, owner, run, scope, sources, digest, permit_id, operation):
    # Same global digest lock as the ordinary path. Never remove the old claim.
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:digest,0))"),
        {"digest": digest},
    )
    permit = (
        conn.execute(
            text(
                "SELECT * FROM vision_grounded_recovery_permits WHERE id=:id FOR UPDATE"
            ),
            {"id": permit_id},
        )
        .mappings()
        .first()
    )
    if not permit:
        raise HTTPException(409, "恢复许可不可用")
    old = (
        conn.execute(
            text("SELECT * FROM vision_grounded_followups WHERE id=:id FOR UPDATE"),
            {"id": permit["supersedes_attempt_id"]},
        )
        .mappings()
        .one()
    )
    if (
        old["status"] != "unknown"
        or "v27_batch" in old["source_snapshot"]
        or old["owner_id"] != owner
        or old["run_id"] != run
        or old["body_key"] != scope["key"]
        or old["request_digest"] != digest
        or permit["request_digest"] != digest
        or permit["source_snapshot_digest"] != snapshot_digest(sources)
        or snapshot_digest(old["source_snapshot"]) != snapshot_digest(sources)
    ):
        raise HTTPException(409, "恢复范围或正文已变化")
    binding = permit_binding(permit)
    prior = (
        conn.execute(
            text(
                "SELECT * FROM vision_grounded_recovery_deliveries WHERE permit_id=:permit OR (owner_id=:owner AND operation_id=:op)"
            ),
            {"permit": permit_id, "owner": owner, "op": operation},
        )
        .mappings()
        .first()
    )
    if prior:
        if prior["permit_id"] != permit_id or prior["owner_id"] != owner:
            raise HTTPException(409, "操作身份冲突")
        return {
            "id": str(prior["id"]),
            "created": False,
            "status": prior["status"],
        }, binding
    # Reusing an ordinary action's operation key is also forbidden.
    if conn.execute(
        text(
            "SELECT 1 FROM vision_grounded_followups WHERE owner_id=:owner AND operation_id=:op"
        ),
        {"owner": owner, "op": operation},
    ).first():
        raise HTTPException(409, "操作身份冲突")
    authorization = permit["authorization_record"]
    if (
        permit["status"] != "authorized"
        or not isinstance(authorization, dict)
        or not authorization.get("user_message_id")
        or not authorization.get("risk_acknowledged")
        or not authorization.get("local_inflight_zero_verified_at")
        or not authorized_recovery(digest, binding)
    ):
        raise HTTPException(403, "一次恢复许可尚未获放行")
    attempt = uuid.uuid4()
    conn.execute(
        text(
            "INSERT INTO vision_grounded_recovery_deliveries(id,owner_id,run_id,body_key,operation_id,question,contract_version,request_digest,source_snapshot,status,permit_id,supersedes_attempt_id,recovery_batch_id) VALUES(:id,:owner,:run,:key,:op,:question,:contract,:digest,CAST(:snapshot AS jsonb),'inflight',:permit,:old,:batch)"
        ),
        {
            "id": attempt,
            "owner": owner,
            "run": run,
            "key": scope["key"],
            "op": operation,
            "question": old["question"],
            "contract": CONTRACT,
            "digest": digest,
            "snapshot": json.dumps(sources, ensure_ascii=False),
            "permit": permit_id,
            "old": old["id"],
            "batch": permit["batch_id"],
        },
    )
    conn.execute(
        text(
            "UPDATE vision_grounded_recovery_permits SET status='consumed',consumed_at=now() WHERE id=:id"
        ),
        {"id": permit_id},
    )
    return {"id": str(attempt), "created": True, "status": "inflight"}, binding


@router.post("/research-runs/{run_id}/grounded-followups/recovery", status_code=202)
def submit_recovery(
    run_id: uuid.UUID,
    body: RecoverySubmit,
    request: Request,
    background: BackgroundTasks,
    operation: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    if not getattr(request.app.state, "allow_v19_trials", False):
        raise HTTPException(403, "本运行环境未开放真实问答试验")
    if body.schema_repair_source_id is not None:
        raise HTTPException(422, "结构修复不能使用历史恢复或诊断许可")
    require_origin(request)
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            scope, sources, digest = prepare(
                conn, run_id, user["id"], body.base, body.question
            )
            if scope["key"] != body.body_key or digest != body.request_digest:
                raise HTTPException(409, "预检内容已变化，请重新预检")
            result, binding = claim_recovery(
                conn,
                user["id"],
                run_id,
                scope,
                sources,
                digest,
                body.permit_id,
                operation,
            )
        if result["created"]:
            background.add_task(
                complete,
                request.app.state.engine,
                uuid.UUID(result["id"]),
                sources["payload"],
                binding,
            )
        return result
    except IntegrityError:
        raise HTTPException(409, "恢复请求已登记，不会重复发送") from None
    except SQLAlchemyError:
        raise HTTPException(503, "恢复状态未确认；不要重发") from None


from .v19_grounded_service import authorized_diagnostic_retest


def completed_failed(row):
    return (
        row["status"] == "failed"
        and row["provider_http"] == 200
        and isinstance(row["error_code"], str)
        and row["error_code"].split(":", 1)[0] == "invalid_response"
        and row["finished_at"] is not None
    )


def diagnostic_binding(permit):
    return {
        "permit_id": str(permit["id"]),
        "batch_id": str(permit["batch_id"]),
        "source_completed_delivery_id": str(permit["source_completed_delivery_id"]),
        "source_snapshot_digest": permit["source_snapshot_digest"],
    }


def diagnostic_preview(conn, owner, run, body_key, digest, sources):
    row = (
        conn.execute(
            text(
                "SELECT p.*, a.source_snapshot, a.status AS source_status, a.provider_http, a.error_code, a.finished_at, r.status AS old_permit_status FROM vision_grounded_diagnostic_permits p JOIN vision_grounded_recovery_deliveries a ON a.id=p.source_completed_delivery_id JOIN vision_grounded_recovery_permits r ON r.id=a.permit_id WHERE a.owner_id=:owner AND a.run_id=:run AND a.body_key=:key AND a.request_digest=:digest"
            ),
            {"owner": owner, "run": run, "key": body_key, "digest": digest},
        )
        .mappings()
        .first()
    )
    if not row:
        return None
    binding = diagnostic_binding(row)
    return {
        **binding,
        "authorized": row["status"] == "authorized"
        and row["request_digest"] == digest
        and row["old_permit_status"] == "consumed"
        and completed_failed({**row, "status": row["source_status"]})
        and row["source_snapshot_digest"]
        == snapshot_digest(sources)
        == snapshot_digest(row["source_snapshot"])
        and authorized_diagnostic_retest(digest, binding),
    }


class DiagnosticSubmit(Submit):
    diagnostic_permit_id: uuid.UUID


def claim_diagnostic(conn, owner, run, scope, sources, digest, permit_id, operation):
    # Same global digest lock as the ordinary path. Never remove the old claim.
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:digest,0))"),
        {"digest": digest},
    )
    permit = (
        conn.execute(
            text(
                "SELECT * FROM vision_grounded_diagnostic_permits WHERE id=:id FOR UPDATE"
            ),
            {"id": permit_id},
        )
        .mappings()
        .first()
    )
    if not permit:
        raise HTTPException(409, "诊断复验许可不可用")
    old = (
        conn.execute(
            text(
                "SELECT * FROM vision_grounded_recovery_deliveries WHERE id=:id FOR UPDATE"
            ),
            {"id": permit["source_completed_delivery_id"]},
        )
        .mappings()
        .one()
    )
    if (
        not completed_failed(old)
        or old["owner_id"] != owner
        or old["run_id"] != run
        or old["body_key"] != scope["key"]
        or old["request_digest"] != digest
        or permit["request_digest"] != digest
        or permit["source_snapshot_digest"] != snapshot_digest(sources)
        or snapshot_digest(old["source_snapshot"]) != snapshot_digest(sources)
    ):
        raise HTTPException(409, "诊断复验范围或正文已变化")
    original_permit = (
        conn.execute(
            text(
                "SELECT status FROM vision_grounded_recovery_permits WHERE id=:id FOR UPDATE"
            ),
            {"id": old["permit_id"]},
        )
        .mappings()
        .first()
    )
    if not original_permit or original_permit["status"] != "consumed":
        raise HTTPException(409, "原恢复许可未消耗")
    binding = diagnostic_binding(permit)
    prior = (
        conn.execute(
            text(
                "SELECT * FROM vision_grounded_diagnostic_deliveries WHERE permit_id=:permit OR (owner_id=:owner AND operation_id=:op)"
            ),
            {"permit": permit_id, "owner": owner, "op": operation},
        )
        .mappings()
        .first()
    )
    if prior:
        if prior["permit_id"] != permit_id or prior["owner_id"] != owner:
            raise HTTPException(409, "操作身份冲突")
        return {
            "id": str(prior["id"]),
            "created": False,
            "status": prior["status"],
        }, binding
    # Reusing an ordinary action's operation key is also forbidden.
    if conn.execute(
        text(
            "SELECT 1 FROM vision_grounded_recovery_deliveries WHERE owner_id=:owner AND operation_id=:op UNION ALL SELECT 1 FROM vision_grounded_followups WHERE owner_id=:owner AND operation_id=:op"
        ),
        {"owner": owner, "op": operation},
    ).first():
        raise HTTPException(409, "操作身份冲突")
    authorization = permit["authorization_record"]
    if (
        permit["status"] != "authorized"
        or not isinstance(authorization, dict)
        or not authorization.get("user_message_id")
        or not authorization.get("risk_acknowledged")
        or not authorization.get("local_inflight_zero_verified_at")
        or not authorized_diagnostic_retest(digest, binding)
    ):
        raise HTTPException(403, "一次诊断复验许可尚未获放行")
    if conn.execute(
        text(
            "SELECT 1 FROM vision_grounded_followups WHERE request_digest=:digest AND status='inflight' UNION ALL SELECT 1 FROM vision_grounded_recovery_deliveries WHERE request_digest=:digest AND status='inflight' UNION ALL SELECT 1 FROM vision_grounded_diagnostic_deliveries WHERE request_digest=:digest AND status='inflight'"
        ),
        {"digest": digest},
    ).first():
        raise HTTPException(409, "同一请求仍在进行中")
    attempt = uuid.uuid4()
    conn.execute(
        text(
            "INSERT INTO vision_grounded_diagnostic_deliveries(id,owner_id,run_id,body_key,operation_id,question,contract_version,request_digest,source_snapshot,status,permit_id,source_completed_delivery_id,diagnostic_batch_id) VALUES(:id,:owner,:run,:key,:op,:question,:contract,:digest,CAST(:snapshot AS jsonb),'inflight',:permit,:old,:batch)"
        ),
        {
            "id": attempt,
            "owner": owner,
            "run": run,
            "key": scope["key"],
            "op": operation,
            "question": old["question"],
            "contract": CONTRACT,
            "digest": digest,
            "snapshot": json.dumps(sources, ensure_ascii=False),
            "permit": permit_id,
            "old": old["id"],
            "batch": permit["batch_id"],
        },
    )
    conn.execute(
        text(
            "UPDATE vision_grounded_diagnostic_permits SET status='consumed',consumed_at=now() WHERE id=:id"
        ),
        {"id": permit_id},
    )
    return {"id": str(attempt), "created": True, "status": "inflight"}, binding


@router.post(
    "/research-runs/{run_id}/grounded-followups/diagnostic-retest", status_code=202
)
def submit_diagnostic(
    run_id: uuid.UUID,
    body: DiagnosticSubmit,
    request: Request,
    background: BackgroundTasks,
    operation: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    if not getattr(request.app.state, "allow_v19_trials", False):
        raise HTTPException(403, "本运行环境未开放真实问答试验")
    if body.schema_repair_source_id is not None:
        raise HTTPException(422, "结构修复不能使用历史恢复或诊断许可")
    require_origin(request)
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            scope, sources, digest = prepare(
                conn, run_id, user["id"], body.base, body.question
            )
            if scope["key"] != body.body_key or digest != body.request_digest:
                raise HTTPException(409, "预检内容已变化，请重新预检")
            result, binding = claim_diagnostic(
                conn,
                user["id"],
                run_id,
                scope,
                sources,
                digest,
                body.diagnostic_permit_id,
                operation,
            )
        if result["created"]:
            background.add_task(
                complete,
                request.app.state.engine,
                uuid.UUID(result["id"]),
                sources["payload"],
                diagnostic_retest=binding,
            )
        return result
    except IntegrityError:
        raise HTTPException(409, "诊断复验请求已登记，不会重复发送") from None
    except SQLAlchemyError:
        raise HTTPException(503, "诊断复验状态未确认；不要重发") from None


def quality_registration(conn, owner, run, body_key, digest, sources):
    from .v19_quality_registration import payload_digest, registration

    permit = registration(digest)
    if not permit:
        return None
    if (
        permit["owner_id"] != str(owner)
        or permit["run_id"] != str(run)
        or permit["body_key"] != body_key
        or permit["payload_digest"] != payload_digest(sources["payload"])
        or CASES[permit["case"]]["question"] != sources["payload"]["question"]
    ):
        return None
    if permit.get("mode") == "source_clarification_ordinary_reuse":
        from .v19_grounded_contract import SOURCE_CLARIFICATIONS

        payload = sources["payload"]
        if payload.get("source_clarification") != SOURCE_CLARIFICATIONS["V19-N02"]:
            return None
        first = (
            conn.execute(
                text(
                    "SELECT question,response,response_digest,status,provider_http,owner_id,run_id,body_key,contract_version FROM vision_grounded_followups WHERE id=:id"
                ),
                {"id": uuid.UUID(permit["source_n01_attempt_id"])},
            )
            .mappings()
            .first()
        )
        if (
            not first
            or first["status"] != "approved"
            or first["provider_http"] != 200
            or first["contract_version"] != CONTRACT
            or str(first["owner_id"]) != str(owner)
            or str(first["run_id"]) != str(run)
            or first["body_key"] != body_key
            or first["question"] != CASES["V19-N01"]["question"]
            or first["response_digest"] != permit["source_n01_response_digest"]
        ):
            return None
        response = first["response"]
        if (
            not isinstance(response, dict)
            or payload_digest(response) != first["response_digest"]
        ):
            return None
        expected_prior = {
            "question": first["question"],
            "answer": response.get("text"),
            "references": response.get("references"),
        }
        if payload.get("prior_turn") != expected_prior:
            return None
        return permit
    source = (
        conn.execute(
            text(
                "SELECT status,response_digest,owner_id,provider_http FROM vision_grounded_diagnostic_deliveries WHERE id=:id"
            ),
            {"id": uuid.UUID(permit["source_rejected_delivery_id"])},
        )
        .mappings()
        .first()
    )
    if (
        not source
        or source["status"] != "rejected"
        or source["provider_http"] != 200
        or str(source["owner_id"]) != str(owner)
        or source["response_digest"] != permit["source_response_digest"]
    ):
        return None
    newer = (
        conn.execute(
            text(
                "SELECT status,response_digest,owner_id,provider_http,contract_version,source_snapshot FROM vision_grounded_followups WHERE id=:id"
            ),
            {"id": uuid.UUID(permit["source_v2_attempt_id"])},
        )
        .mappings()
        .first()
    )
    if (
        not newer
        or newer["status"] != "rejected"
        or newer["provider_http"] != 200
        or newer["contract_version"] != "vision-v19-grounded-followup-v2"
        or str(newer["owner_id"]) != str(owner)
        or newer["response_digest"] != permit["source_v2_response_digest"]
    ):
        return None
    prior_registration = newer["source_snapshot"].get("quality_fix", {})
    if (
        prior_registration.get("source_rejected_delivery_id")
        != permit["source_rejected_delivery_id"]
        or prior_registration.get("source_response_digest")
        != permit["source_response_digest"]
    ):
        return None
    latest = (
        conn.execute(
            text(
                "SELECT status,response_digest,owner_id,provider_http,contract_version,source_snapshot FROM vision_grounded_followups WHERE id=:id"
            ),
            {"id": uuid.UUID(permit["source_v3_attempt_id"])},
        )
        .mappings()
        .first()
    )
    if (
        not latest
        or latest["status"] != "rejected"
        or latest["provider_http"] != 200
        or latest["contract_version"] != "vision-v19-grounded-followup-v3"
        or str(latest["owner_id"]) != str(owner)
        or latest["response_digest"] != permit["source_v3_response_digest"]
    ):
        return None
    latest_registration = latest["source_snapshot"].get("quality_fix", {})
    if any(
        latest_registration.get(k) != permit[k]
        for k in (
            "source_rejected_delivery_id",
            "source_response_digest",
            "source_v2_attempt_id",
            "source_v2_response_digest",
        )
    ):
        return None
    return permit
