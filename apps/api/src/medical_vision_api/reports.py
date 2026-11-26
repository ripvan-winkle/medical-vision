"""Read-only, owner-bound report inputs for an explicitly selected attempt."""

import hashlib
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .daily_knowledge_access import summary_readable
from .identity import current
from .image_routes import private_file
from .result_overview import saved_reading_matches
from .review_drafts import digest, owned_record

router = APIRouter(prefix="/api/research-runs/{run_id}/revisions/{revision_id}/report")


def pick(value, keys):
    if not isinstance(value, dict):
        return value
    return {key: value[key] for key in keys if key in value}


def report_source(value):
    result = pick(
        value,
        (
            "source_label",
            "source_kind",
            "view_evidence",
            "model_version",
            "preprocessing_version",
            "is_synthetic",
            "input_sha256",
            "saved_sha256",
            "width",
            "height",
            "evidence",
            "explanation",
            "result_overview",
            "result_reading",
        ),
    )
    if isinstance(result.get("evidence"), list):
        result["evidence"] = [
            pick(item, ("reference", "label", "score")) for item in result["evidence"]
        ]
    if isinstance(result.get("explanation"), dict):
        result["explanation"] = pick(result["explanation"], ("items",))
        items = result["explanation"].get("items")
        if isinstance(items, list):
            result["explanation"]["items"] = [
                pick(item, ("reference", "text")) for item in items
            ]
    if isinstance(result.get("result_reading"), dict):
        reading = pick(result["result_reading"], ("version", "focus", "items", "limitation", "common_original_limitation"))
        if isinstance(reading.get("items"), list):
            reading["items"] = [pick(item, ("reference", "text", "show_original")) for item in reading["items"]]
        result["result_reading"] = reading
    return result


def report_content(value):
    result = pick(value, ("items", "note", "summary", "review_bindings"))
    if isinstance(result, dict) and isinstance(result.get("items"), dict):
        result["items"] = {
            key: pick(item, ("text", "opinion", "reason"))
            for key, item in result["items"].items()
        }
    if isinstance(result, dict) and isinstance(result.get("review_bindings"), dict):
        bindings = {}
        for reference, item in result["review_bindings"].items():
            binding = pick(item, ("text", "origin", "basis"))
            if isinstance(binding, dict) and "basis" in binding:
                binding["basis"] = pick(binding["basis"], ("text", "origin"))
            bindings[reference] = binding
        result["review_bindings"] = bindings
    return result


def report_result(value):
    result = pick(value, ("issues",))
    if isinstance(result, dict) and isinstance(result.get("issues"), list):
        result["issues"] = [
            pick(item, ("reference", "code")) for item in result["issues"]
        ]
    return result


def owned_revision(conn, run_id, revision_id, owner):
    record_id = owned_record(conn, run_id, owner)
    row = (
        conn.execute(
            text(
                "SELECT id,record_id,number,saved_at,content,source_snapshot,content_digest,source_digest,parent_id,to_jsonb(v)->>'continuation_source_id' AS continuation_source_id FROM vision_revisions v WHERE id=:revision AND run_id=:run AND owner_id=:owner AND record_id=:record"
            ),
            {
                "revision": revision_id,
                "run": run_id,
                "owner": owner,
                "record": record_id,
            },
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(404, "版本不存在或无权访问")
    return row


def attempt_row(conn, run_id, revision_id, attempt_id):
    row = (
        conn.execute(
            text(
                "SELECT c.id,c.attempt,c.status,c.rule_version,c.created_at,c.content_digest,c.source_digest,t.finished_at,t.result,t.error_code FROM vision_revision_checks c LEFT JOIN vision_check_runtime t ON t.attempt_id=c.id WHERE c.id=:attempt AND c.run_id=:run AND c.revision_id=:revision"
            ),
            {"attempt": attempt_id, "run": run_id, "revision": revision_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(404, "检查尝试不存在或无权访问")
    return row


def verify_binding(revision, attempt, run_id):
    if (
        attempt["content_digest"] != revision["content_digest"]
        or attempt["source_digest"] != revision["source_digest"]
        or digest(revision["content"]) != revision["content_digest"]
    ):
        raise HTTPException(409, "保存版本与检查绑定不一致")
    source = revision["source_snapshot"]
    if not isinstance(source, dict):
        raise HTTPException(409, "版本来源不可用")
    if not saved_reading_matches(source):
        raise HTTPException(409, "版本解读快照无法核对")
    explanation = source.get("explanation")
    if (
        isinstance(source.get("evidence"), list)
        and isinstance(explanation, dict)
        and isinstance(explanation.get("items"), list)
    ):
        actual = digest(
            {
                "run_id": str(run_id),
                "evidence": source["evidence"],
                "originals": explanation["items"],
            }
        )
        if actual != revision["source_digest"]:
            raise HTTPException(409, "版本来源与检查绑定不一致")


@router.get("/attempts")
def attempts(run_id: uuid.UUID, revision_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.connect().execution_options(
            isolation_level="REPEATABLE READ"
        ) as conn:
            revision = owned_revision(conn, run_id, revision_id, user["id"])
            rows = (
                conn.execute(
                    text(
                        "SELECT id,attempt,status,rule_version,created_at FROM vision_revision_checks WHERE run_id=:run AND revision_id=:revision ORDER BY attempt"
                    ),
                    {"run": run_id, "revision": revision_id},
                )
                .mappings()
                .all()
            )
            return {
                **({"revisionNumber": revision["number"]} if rows else {}),
                "items": [
                    {
                        "id": str(row["id"]),
                        "attempt": row["attempt"],
                        "status": row["status"],
                        "ruleVersion": row["rule_version"],
                        "createdAt": row["created_at"],
                    }
                    for row in rows
                ]
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "报告服务暂不可用") from exc


@router.get("/attempts/{attempt_id}/snapshot")
def snapshot(
    run_id: uuid.UUID, revision_id: uuid.UUID, attempt_id: uuid.UUID, request: Request
):
    user = current(request)
    try:
        with request.app.state.engine.connect().execution_options(
            isolation_level="REPEATABLE READ"
        ) as conn:
            revision = owned_revision(conn, run_id, revision_id, user["id"])
            attempt = attempt_row(conn, run_id, revision_id, attempt_id)
            verify_binding(revision, attempt, run_id)
            if not summary_readable(conn, request.app.state.generation_services, user["id"], revision["content"].get("summary", [])):
                raise HTTPException(403, "报告包含已撤权的知识内容")
            binding = {
                "recordId": str(revision["record_id"]),
                "runId": str(run_id),
                "revisionId": str(revision_id),
                "contentDigest": revision["content_digest"],
                "sourceDigest": revision["source_digest"],
            }
            lineage={}
            if revision["continuation_source_id"]:
                numbers=dict(conn.execute(text("""
                    SELECT id::text,number FROM vision_revisions WHERE run_id=:run AND owner_id=:owner
                """),{"run":run_id,"owner":user["id"]}).all())
                source=revision["continuation_source_id"]
                parent=str(revision["parent_id"])
                lineage={"continuationSource":{"id":source,"number":numbers[source]},
                         "parent":{"id":parent,"number":numbers[parent]}}
            return {
                "selection": {**binding, "attemptId": str(attempt_id)},
                "revision": {
                    "recordId": binding["recordId"],
                    "runId": binding["runId"],
                    "id": binding["revisionId"],
                    "contentDigest": binding["contentDigest"],
                    "sourceDigest": binding["sourceDigest"],
                    "number": revision["number"],
                    "savedAt": revision["saved_at"],
                    "content": report_content(revision["content"]),
                    **lineage,
                    "source": report_source(revision["source_snapshot"]),
                },
                "check": {
                    "runId": str(run_id),
                    "revisionId": str(revision_id),
                    "contentDigest": attempt["content_digest"],
                    "sourceDigest": attempt["source_digest"],
                    "id": str(attempt["id"]),
                    "attempt": attempt["attempt"],
                    "status": attempt["status"],
                    "ruleVersion": attempt["rule_version"],
                    "createdAt": attempt["created_at"],
                    "finishedAt": attempt["finished_at"],
                    "errorCode": attempt["error_code"],
                    "result": report_result(attempt["result"]),
                },
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "报告服务暂不可用") from exc


@router.get("/attempts/{attempt_id}/access")
def access(
    run_id: uuid.UUID, revision_id: uuid.UUID, attempt_id: uuid.UUID, request: Request
):
    user = current(request)
    try:
        with request.app.state.engine.connect().execution_options(
            isolation_level="REPEATABLE READ"
        ) as conn:
            revision = owned_revision(conn, run_id, revision_id, user["id"])
            attempt = attempt_row(conn, run_id, revision_id, attempt_id)
            verify_binding(revision, attempt, run_id)
            return {"authorized": True, "userId": str(user["id"])}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "报告服务暂不可用") from exc


@router.get("/attempts/{attempt_id}/image")
def image(
    run_id: uuid.UUID, revision_id: uuid.UUID, attempt_id: uuid.UUID, request: Request
):
    user = current(request)
    try:
        with request.app.state.engine.connect().execution_options(
            isolation_level="REPEATABLE READ"
        ) as conn:
            revision = owned_revision(conn, run_id, revision_id, user["id"])
            attempt = attempt_row(conn, run_id, revision_id, attempt_id)
            verify_binding(revision, attempt, run_id)
            source = revision["source_snapshot"]
            row = (
                conn.execute(
                    text(
                        "SELECT i.id,i.storage_key,i.saved_sha256,e.saved_sha256 AS evidence_sha256 "
                        "FROM vision_research_runs r "
                        "JOIN vision_image_records rec ON rec.id=r.record_id AND rec.owner_id=r.owner_id "
                        "JOIN vision_image_inputs i ON i.id=rec.input_id AND i.owner_id=r.owner_id "
                        "JOIN vision_research_evidence e ON e.run_id=r.id "
                        "WHERE r.id=:run AND r.owner_id=:owner AND rec.id=:record"
                    ),
                    {
                        "run": run_id,
                        "owner": user["id"],
                        "record": revision["record_id"],
                    },
                )
                .mappings()
                .first()
            )
            if (
                not row
                or str(row["id"]) != str(source.get("input_id"))
                or row["saved_sha256"] != source.get("saved_sha256")
                or row["evidence_sha256"] != row["saved_sha256"]
            ):
                raise HTTPException(410, "报告影像不可用")
            try:
                data = private_file(row["storage_key"]).read_bytes()
                if hashlib.sha256(data).hexdigest() != row["saved_sha256"]:
                    raise ValueError("image digest mismatch")
            except (OSError, ValueError, HTTPException) as exc:
                raise HTTPException(410, "报告影像不可用") from exc
            return Response(
                data,
                media_type="image/png",
                headers={
                    "Cache-Control": "private, no-store",
                    "X-Content-Type-Options": "nosniff",
                },
            )
    except SQLAlchemyError as exc:
        raise HTTPException(503, "报告服务暂不可用") from exc
