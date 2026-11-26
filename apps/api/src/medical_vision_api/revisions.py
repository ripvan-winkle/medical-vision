"""Explicit owner-scoped revision saves; checks are queued but not executed here."""

import unicodedata
import uuid
from typing import Annotated, Literal, NotRequired, TypedDict, cast

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .daily_knowledge_access import visible_summary
from .identity import current, require_origin
from .result_overview import result_overview, result_reading
from .review_drafts import (
    REFERENCES,
    DraftItem,
    canonical,
    digest,
    is_current_run,
    owned_base,
    owned_record,
    reanalysis_draft_stamp,
)
from .review_drafts import (
    locked as lock_draft,
)

router = APIRouter(prefix="/api")


class EffectiveItem(TypedDict):
    text: str
    opinion: str
    reason: str


class ReviewPassage(TypedDict):
    text: str
    origin: Literal["item_reading", "machine_original", "reviewer"]


class ReviewBinding(ReviewPassage):
    basis: NotRequired[ReviewPassage]


class EffectiveContent(TypedDict):
    items: dict[str, EffectiveItem]
    note: str
    summary: NotRequired[list[dict]]
    review_bindings: NotRequired[dict[str, ReviewBinding]]


class RevisionSummary(TypedDict):
    id: str
    number: int
    saved_at: str


class InitialCheck(TypedDict):
    attempt_id: str
    status: Literal["queued"]


class CreatedReceipt(TypedDict):
    outcome: Literal["created"]
    revision: RevisionSummary
    initial_check: InitialCheck


class UnchangedReceipt(TypedDict):
    outcome: Literal["unchanged"]
    revision: RevisionSummary | None


class StaleReceipt(TypedDict):
    code: Literal["stale_base", "stale_continuation", "stale_run", "stale_reading"]
    current_revision_id: str | None


SaveReceipt = CreatedReceipt | UnchangedReceipt | StaleReceipt


class SaveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_revision_id: uuid.UUID | None
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    reading_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    items: dict[str, DraftItem]
    note: str = Field(max_length=8192)
    summary: list[dict] | None = None
    reanalysis_draft_revision: int | None = Field(default=None, ge=0, strict=True)
    covered_draft_revision: int | None = Field(default=None, gt=0, strict=True)
    continuation_source_id: uuid.UUID | None = None
    continuation_draft_revision: int | None = Field(default=None, gt=0, strict=True)


def normalized(value: str) -> str:
    return unicodedata.normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))


def initial_content(originals) -> EffectiveContent:
    return {
        "items": {
            ref: {
                "text": normalized(originals[ref]["text"]),
                "opinion": "未复核",
                "reason": "",
            }
            for ref in REFERENCES
        },
        "note": "",
    }


def effective_content(prior: EffectiveContent, edited_items, edited_note, selected_summary) -> EffectiveContent:
    items: dict[str, EffectiveItem] = {}
    for ref in REFERENCES:
        item = edited_items[ref]
        reason = normalized(item.reason)
        items[ref] = {
            "text": normalized(item.text) if item.text is not None else prior["items"][ref]["text"],
            "opinion": item.opinion,
            "reason": reason if reason.strip() else "",
        }
    note = normalized(edited_note)
    content: EffectiveContent = {"items": items, "note": note if note.strip() else ""}
    selected_summary = prior.get("summary", []) if selected_summary is None else selected_summary
    if selected_summary:
        content["summary"] = selected_summary
    return content


def draft_fields(content: EffectiveContent) -> EffectiveContent:
    fields = content.copy()
    fields.pop("review_bindings", None)
    return fields


def review_bindings(content: EffectiveContent, originals, reading) -> dict[str, ReviewBinding]:
    readings = {item["reference"]: item["text"] for item in (reading or {}).get("items", [])}
    limit = (reading or {}).get("common_original_limitation")

    def passage(text: str) -> str:
        if limit and text.endswith(limit):
            return text.removesuffix(limit).rstrip() or text
        return text

    result: dict[str, ReviewBinding] = {}
    for ref in REFERENCES:
        original = normalized(originals[ref]["text"])
        current = normalized(content["items"][ref]["text"])
        item_reading = readings.get(ref)
        basis: ReviewPassage = (
            {"text": normalized(item_reading), "origin": "item_reading"}
            if item_reading else {"text": passage(original), "origin": "machine_original"}
        )
        if current == original or current == basis["text"]:
            result[ref] = {"text": basis["text"], "origin": basis["origin"]}
        else:
            result[ref] = {"text": passage(current), "origin": "reviewer", "basis": basis}
    return result


def validate_payload(raw):
    try:
        body = SaveBody.model_validate(raw)
    except ValidationError as exc:
        return None, [
            {"path": ".".join(map(str, e["loc"])), "code": e["type"]}
            for e in exc.errors()
        ]
    errors = []
    if set(body.items) != set(REFERENCES):
        errors.append({"path": "items", "code": "references"})
    for ref, item in body.items.items():
        if item.text is not None and not normalized(item.text).strip():
            errors.append({"path": f"items.{ref}.text", "code": "required"})
        if item.opinion in ("存疑", "不同意") and not normalized(item.reason).strip():
            errors.append({"path": f"items.{ref}.reason", "code": "required"})
    return body, errors


def request_fingerprint(body):
    items = {}
    for ref in REFERENCES:
        item = body.items[ref]
        reason = normalized(item.reason)
        items[ref] = {
            "text": normalized(item.text) if item.text is not None else None,
            "opinion": item.opinion,
            "reason": reason if reason.strip() else "",
        }
    note = normalized(body.note)
    value = {
            "base_revision_id": str(body.base_revision_id)
            if body.base_revision_id
            else None,
            "source_digest": body.source_digest,
            "items": items,
            "note": note if note.strip() else "",
        }
    if body.summary is not None:
        value["summary"] = body.summary
    if body.reading_digest is not None:
        value["reading_digest"] = body.reading_digest
    if body.reanalysis_draft_revision is not None:
        value["reanalysis_draft_revision"] = body.reanalysis_draft_revision
    if body.covered_draft_revision is not None:
        value["covered_draft_revision"] = body.covered_draft_revision
    if body.continuation_source_id is not None or body.continuation_draft_revision is not None:
        value["continuation_source_id"] = str(body.continuation_source_id) if body.continuation_source_id else None
        value["continuation_draft_revision"] = body.continuation_draft_revision
    return digest(value)


def source_snapshot(conn, run_id):
    return dict(
        conn.execute(
            text(
                "SELECT e.items AS evidence,e.model_version,e.preprocessing_version,e.input_sha256,e.saved_sha256,e.is_synthetic,s.result AS explanation,i.id AS input_id,i.source_kind,i.source_label,i.view_evidence,i.width,i.height FROM vision_research_runs r JOIN vision_research_evidence e ON e.run_id=r.id JOIN vision_research_stages s ON s.run_id=r.id AND s.name='explanation' JOIN vision_image_records rec ON rec.id=r.record_id JOIN vision_image_inputs i ON i.id=rec.input_id WHERE r.id=:run"
            ),
            {"run": run_id},
        )
        .mappings()
        .one()
    )


def latest(conn, run_id):
    return (
        conn.execute(
            text(
                "SELECT id,number,saved_at,content,source_digest FROM vision_revisions WHERE run_id=:run ORDER BY number DESC LIMIT 1"
            ),
            {"run": run_id},
        )
        .mappings()
        .first()
    )


def summary(row) -> RevisionSummary | None:
    return (
        {
            "id": str(row["id"]),
            "number": row["number"],
            "saved_at": row["saved_at"].isoformat(),
        }
        if row
        else None
    )


def serialize_snapshot(snapshot):
    snapshot["input_id"] = str(snapshot["input_id"])
    return snapshot


@router.get("/research-runs/{run_id}/revision-head")
def revision_head(run_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            owned_record(conn, run_id, user["id"])
            _, base = owned_base(conn, run_id, user["id"])
            head = latest(conn, run_id)
            has_check_heads = conn.execute(
                text("SELECT to_regclass('public.vision_check_heads') IS NOT NULL")
            ).scalar_one()
            check = (
                conn.execute(
                    text(
                        "SELECT c.status FROM vision_check_heads h JOIN vision_revision_checks c ON c.id=h.attempt_id AND c.revision_id=h.revision_id WHERE h.revision_id=:revision"
                        if has_check_heads
                        else "SELECT status FROM vision_revision_checks WHERE revision_id=:revision ORDER BY attempt DESC LIMIT 1"
                    ),
                    {"revision": head["id"]},
                ).scalar_one_or_none()
                if head
                else None
            )
            return {
                "latest": summary(head),
                "content": visible_summary(conn, request.app.state.generation_services, user["id"], draft_fields(head["content"])) if head else None,
                "check_status": check,
                "source_digest": base,
                "can_edit": True,
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "版本服务暂不可用") from exc


@router.get("/research-runs/{run_id}/revision-operations/{operation_id}")
def operation(run_id: uuid.UUID, operation_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            owned_record(conn, run_id, user["id"])
            row = (
                conn.execute(
                    text(
                        "SELECT http_status,receipt FROM vision_revision_operations WHERE run_id=:run AND owner_id=:owner AND operation_id=:op"
                    ),
                    {"run": run_id, "owner": user["id"], "op": operation_id},
                )
                .mappings()
                .first()
            )
            return (
                {
                    "lookup": "resolved",
                    "http_status": row["http_status"],
                    "receipt": row["receipt"],
                }
                if row
                else {"lookup": "unknown"}
            )
    except SQLAlchemyError as exc:
        raise HTTPException(503, "版本服务暂不可用") from exc


@router.post("/research-runs/{run_id}/revisions")
def save(
    run_id: uuid.UUID,
    request: Request,
    raw: dict,
    idempotency_key: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    require_origin(request)
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            record = owned_record(conn, run_id, user["id"])
            body, errors = validate_payload(raw)
            if errors:
                return JSONResponse(
                    {"code": "validation_failed", "fields": errors}, status_code=422
                )
            fingerprint = request_fingerprint(body)
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {"key": "revision:" + str(run_id)},
            )
            existing = (
                conn.execute(
                    text(
                        "SELECT fingerprint,http_status,receipt FROM vision_revision_operations WHERE run_id=:run AND owner_id=:owner AND operation_id=:op"
                    ),
                    {"run": run_id, "owner": user["id"], "op": idempotency_key},
                )
                .mappings()
                .first()
            )
            if existing:
                if existing["fingerprint"] != fingerprint:
                    return JSONResponse(
                        {"code": "operation_payload_mismatch"}, status_code=409
                    )
                return JSONResponse(
                    existing["receipt"], status_code=existing["http_status"]
                )
            _, base = owned_base(conn, run_id, user["id"])
            head = latest(conn, run_id)
            draft_stamp = None
            continuation = body.continuation_source_id
            continuation_id = str(continuation) if continuation else None
            checking_continuation = continuation is not None or body.continuation_draft_revision is not None
            if (
                body.reanalysis_draft_revision is not None
                or body.covered_draft_revision is not None
                or checking_continuation
            ):
                lock_draft(conn, run_id)
            if body.reanalysis_draft_revision is not None:
                draft_stamp = reanalysis_draft_stamp(conn,run_id,user["id"])
            draft = None
            valid_continuation = True
            if checking_continuation or body.covered_draft_revision is not None:
                draft = conn.execute(
                    text("""
                        SELECT revision, base_token, to_jsonb(d)->>'continuation_source_id' AS continuation_source_id
                        FROM vision_review_drafts d WHERE run_id=:run AND owner_id=:owner AND record_id=:record
                    """),
                    {"run": run_id, "owner": user["id"], "record": record},
                ).mappings().first()
                if checking_continuation:
                    valid_continuation = bool(
                        continuation_id and draft
                        and draft["continuation_source_id"] == continuation_id
                        and draft["revision"] == body.continuation_draft_revision
                        and draft["base_token"] == base
                        and is_current_run(conn, run_id, record, user["id"])
                    )
            receipt: SaveReceipt
            if not valid_continuation:
                status,receipt=409,{"code":"stale_continuation","current_revision_id":str(head["id"]) if head else None}
            elif not is_current_run(conn, run_id, record, user["id"]):
                status, receipt = (
                    409,
                    {"code": "stale_run", "current_revision_id": str(head["id"]) if head else None},
                )
            elif (
                (draft_stamp is not None and draft_stamp["revision"] != body.reanalysis_draft_revision)
                or body.source_digest != base
                or (head and head["source_digest"] != base)
                or body.base_revision_id != (head["id"] if head else None)
            ):
                status = 409
                receipt = {
                    "code": "stale_base",
                    "current_revision_id": str(head["id"]) if head else None,
                }
            else:
                snapshot = serialize_snapshot(source_snapshot(conn, run_id))
                overview = result_overview(run_id, snapshot["source_kind"], {
                    **snapshot, "items": snapshot["evidence"],
                })
                check_stage = conn.execute(text("""
                    SELECT status, result FROM vision_research_stages
                    WHERE run_id=:run AND name='check'
                """), {"run": run_id}).mappings().first()
                check = check_stage["result"] if check_stage else None
                if overview:
                    if generated := (check or {}).get("overview_generation"):
                        overview["generation"] = generated
                    snapshot["result_overview"] = overview
                reading = result_reading(
                    snapshot["evidence"], snapshot["explanation"], overview,
                    check if check_stage and check_stage["status"] == "succeeded" else None,
                )
                reading_digest = digest([overview, reading])
                if reading:
                    snapshot["result_reading"] = reading
                    snapshot["reading_digest"] = reading_digest
                originals = {
                    item["reference"]: item for item in snapshot["explanation"]["items"]
                }
                prior = head["content"] if head else initial_content(originals)
                if body.summary is not None:
                    from .summary_sources import validate_summary
                    validate_summary(conn, user["id"], run_id, body.summary, request.app.state.generation_services)
                content = effective_content(visible_summary(conn, request.app.state.generation_services, user["id"], prior), body.items, body.note, body.summary)
                if body.reading_digest is not None and body.reading_digest != reading_digest:
                    status, receipt = 409, {"code": "stale_reading", "current_revision_id": str(head["id"]) if head else None}
                elif content == draft_fields(prior):
                    status, receipt = (
                        200,
                        {"outcome": "unchanged", "revision": summary(head)},
                    )
                else:
                    revision_id, attempt_id = uuid.uuid4(), uuid.uuid4()
                    content["review_bindings"] = review_bindings(content, originals, reading)
                    content_hash = digest(content)
                    continuation_column=",continuation_source_id" if continuation else ""
                    continuation_value=",:continuation" if continuation else ""
                    row = (
                        conn.execute(
                            text(
                                f"INSERT INTO vision_revisions(id,run_id,record_id,owner_id,number,parent_id,source_digest,content_digest,normalization_version,content,source_snapshot{continuation_column}) VALUES(:id,:run,:record,:owner,:number,:parent,:source,:hash,'nfc-lf-v1',CAST(:content AS jsonb),CAST(:snapshot AS jsonb){continuation_value}) RETURNING id,number,saved_at"
                            ),
                            {
                                "id": revision_id,
                                "run": run_id,
                                "record": record,
                                "owner": user["id"],
                                "number": head["number"] + 1 if head else 1,
                                "parent": head["id"] if head else None,
                                "source": base,
                                "hash": content_hash,
                                "content": canonical(content),
                                "snapshot": canonical(snapshot),
                                "continuation":continuation,
                            },
                        )
                        .mappings()
                        .one()
                    )
                    conn.execute(
                        text(
                            "INSERT INTO vision_revision_checks(id,run_id,revision_id,attempt,content_digest,source_digest,rule_version,status) VALUES(:id,:run,:revision,1,:hash,:source,'reference-score-check-v1','queued')"
                        ),
                        {
                            "id": attempt_id,
                            "run": run_id,
                            "revision": revision_id,
                            "hash": content_hash,
                            "source": base,
                        },
                    )
                    if conn.execute(
                        text(
                            "SELECT to_regclass('public.vision_check_heads') IS NOT NULL"
                        )
                    ).scalar_one():
                        conn.execute(
                            text(
                                "INSERT INTO vision_check_heads(revision_id,attempt_id) VALUES(:revision,:attempt)"
                            ),
                            {"revision": revision_id, "attempt": attempt_id},
                        )
                    status, receipt = (
                        201,
                        {
                            "outcome": "created",
                            "revision": cast(RevisionSummary, summary(row)),
                            "initial_check": {
                                "attempt_id": str(attempt_id),
                                "status": "queued",
                            },
                        },
                    )
            stored_receipt = dict(receipt)
            if draft_stamp is not None and status in (200, 201):
                stored_receipt["reanalysis_draft"] = draft_stamp
            if (
                status in (200, 201) and receipt.get("revision") and draft
                and body.covered_draft_revision == draft["revision"]
                and draft["base_token"] == base and draft["continuation_source_id"] == continuation_id
            ):
                stored_receipt["covered_draft_revision"] = draft["revision"]
            conn.execute(
                text(
                    "INSERT INTO vision_revision_operations(run_id,owner_id,operation_id,fingerprint,http_status,receipt) VALUES(:run,:owner,:op,:fingerprint,:status,CAST(:receipt AS jsonb))"
                ),
                {
                    "run": run_id,
                    "owner": user["id"],
                    "op": idempotency_key,
                    "fingerprint": fingerprint,
                    "status": status,
                    "receipt": canonical(stored_receipt),
                },
            )
        return JSONResponse(stored_receipt, status_code=status)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "版本服务暂不可用") from exc
