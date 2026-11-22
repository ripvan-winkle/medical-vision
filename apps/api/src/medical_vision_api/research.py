"""Owner-scoped research runs; external explanation is disabled by default."""

import hashlib
import json
import os
import threading
import uuid
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .cv_adapter import CVUnavailable, run_cv
from .explainer import (
    PROMPT_VERSION,
    PROVIDER,
    ExplainerConfig,
    ExplainerError,
    explain,
)
from .identity import COOKIE, current, require_origin
from .identity import digest as session_digest
from .image_regions import regions_for_image
from .image_routes import private_file, verified_private_image
from .images import UnsupportedImageDepth, require_research_bit_depth
from .production_capacity import admit, execution_slot
from .research_generation import (
    GenerationServices,
    active_generation_session,
    overview_generation,
)
from .result_overview import LOCAL_SCORE_LIMITATION, result_overview, result_reading
from .review_drafts import digest, reanalysis_draft_stamp
from .run_contract import (
    check_explanations,
    evidence_items,
    explanation_focus,
    explanation_request,
    explanation_selection,
)

router = APIRouter(prefix="/api")
STAGES = ("prepare", "cv", "evidence", "explanation", "check")


def evidence_fingerprint(items: list[dict[str, Any]]) -> str:
    payload = json.dumps(
        explanation_request(items),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class OneShotExternalPermit:
    """Explicit one-attempt capability scoped to one run and its exact evidence."""

    def __init__(self, run_id: uuid.UUID, evidence_sha256: str):
        self._run_id = run_id
        self._evidence_sha256 = evidence_sha256
        self._lock = threading.Lock()
        self._used = False

    def consume(self, run_id: uuid.UUID | None, items: list[dict[str, Any]]) -> bool:
        with self._lock:
            if (
                self._used
                or run_id != self._run_id
                or evidence_fingerprint(items) != self._evidence_sha256
            ):
                return False
            self._used = True
            return True


@dataclass(frozen=True)
class ExplanationService:
    """An in-process capability; configuration alone never grants network access."""

    config: ExplainerConfig
    authorized: bool = False
    transport: httpx.BaseTransport | None = None
    source: str = "external"
    permit: OneShotExternalPermit | None = None

    def __post_init__(self):
        if self.source not in ("external", "test_transport"):
            raise ValueError("invalid explanation source")
        if self.source == "test_transport" and not isinstance(
            self.transport, httpx.MockTransport
        ):
            raise ValueError("test source requires MockTransport")
        if self.source == "external" and (
            self.transport is not None or self.permit is None
        ):
            raise ValueError(
                "external source requires a one-shot permit and no test transport"
            )
        if self.source == "test_transport" and self.permit is not None:
            raise ValueError("test source cannot consume an external permit")


class StageFailure(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@contextmanager
def execution_lock(engine, run_id):
    with engine.connect() as conn:
        acquired = conn.execute(
            text("SELECT pg_try_advisory_lock(hashtextextended(:id, 0))"),
            {"id": str(run_id)},
        ).scalar_one()
        try:
            yield acquired
        finally:
            if acquired:
                conn.execute(
                    text("SELECT pg_advisory_unlock(hashtextextended(:id, 0))"),
                    {"id": str(run_id)},
                )


def recover_orphans(engine):
    with engine.connect() as conn:
        if not conn.execute(
            text("SELECT to_regclass('public.vision_research_runs')")
        ).scalar_one():
            return
        ids = (
            conn.execute(
                text(
                    "SELECT id FROM vision_research_runs WHERE status IN ('queued','running')"
                )
            )
            .scalars()
            .all()
        )
    for run_id in ids:
        recover_run(engine, run_id, include_queued=True)


def recover_run(engine, run_id, *, include_queued=False):
    with execution_lock(engine, run_id) as acquired:
        if not acquired:
            return
        with engine.begin() as conn:
            status = conn.execute(
                text("SELECT status FROM vision_research_runs WHERE id=:id FOR UPDATE"),
                {"id": run_id},
            ).scalar_one_or_none()
            if status != "running" and not (include_queued and status == "queued"):
                return
            conn.execute(
                text(
                    "UPDATE vision_research_attempts SET status='interrupted',finished_at=now(),error_code='interrupted' WHERE run_id=:id AND status='running'"
                ),
                {"id": run_id},
            )
            conn.execute(
                text(
                    "UPDATE vision_research_stages SET status='interrupted',error_code='interrupted',updated_at=now() WHERE run_id=:id AND status='running'"
                ),
                {"id": run_id},
            )
            conn.execute(
                text(
                    "UPDATE vision_research_runs SET status='interrupted',updated_at=now() WHERE id=:id AND status IN ('queued','running')"
                ),
                {"id": run_id},
            )


def is_test_input(row: dict[str, Any]) -> bool:
    allowed = {
        x.strip().lower()
        for x in os.environ.get("VISION_V03_TEST_IMAGE_HASHES", "").split(",")
        if x.strip()
    }
    return (
        os.environ.get("VISION_LOCAL_HTTP") == "1"
        and row["source_kind"] == "upload"
        and row["input_sha256"] in allowed
    )


def run_stage(
    name: str,
    row: dict[str, Any],
    prior: dict[str, Any],
    *,
    explanation_service: ExplanationService | None = None,
    run_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    if name == "prepare":
        try:
            require_research_bit_depth(verified_private_image(private_file(row["storage_key"]), row["saved_sha256"]))
        except UnsupportedImageDepth as exc:
            raise StageFailure("unsupported_bit_depth") from exc
        except OSError as exc:
            raise StageFailure("image_unavailable") from exc
        return {"synthetic": is_test_input(row)}
    synthetic = prior["prepare"]["synthetic"]
    if synthetic and os.environ.get("VISION_V03_TEST_FAIL_STAGE") == name:
        raise StageFailure("synthetic_test_failure")
    if name == "cv":
        if synthetic:
            return {
                "scores": [0.123456789, 0.234567891, None, 0.456789123, 0.567891234],
                "model": "synthetic-fixture-v1",
                "preprocessing": "synthetic-fixture-v1",
            }
        try:
            return run_cv(row)
        except CVUnavailable as exc:
            code = "unsupported_bit_depth" if str(exc) == "unsupported_bit_depth" else "cv_unavailable"
            raise StageFailure(code) from exc
    if name == "evidence":
        return {"items": evidence_items(prior["cv"]["scores"])}
    if name == "explanation":
        if explanation_service is not None:
            if explanation_service.source == "external" and (
                not explanation_service.authorized
                or explanation_service.permit is None
                or not explanation_service.permit.consume(
                    run_id, prior["evidence"]["items"]
                )
            ):
                raise StageFailure("explanation_unavailable")
            try:
                items = explain(
                    explanation_service.config,
                    prior["evidence"]["items"],
                    authorized=explanation_service.authorized,
                    transport=explanation_service.transport,
                    strict_text=explanation_service.source == "external",
                )
            except ExplainerError as exc:
                code = str(exc)
                safe_categories = {
                    "provider_json",
                    "provider_envelope",
                    "incomplete_output",
                    "content_json",
                    "content_structure",
                    "items_count",
                    "item_shape",
                    "content_unsafe",
                    "content_mismatch",
                }
                raise StageFailure(
                    "explanation_" + code
                    if code in safe_categories
                    else "explanation_timeout"
                    if code == "timeout"
                    else "explanation_unavailable"
                ) from exc
            return {
                "items": items,
                "source": explanation_service.source,
                "provider": PROVIDER,
                "model": explanation_service.config.model,
                "prompt_version": PROMPT_VERSION,
            }
        if not synthetic:
            items = prior["evidence"]["items"]

            def explain_score(item):
                score = item["score"]
                if score is None:
                    status = "该标签的模型分数缺失，不应当作有效分数。"
                elif score == 0:
                    status = "该标签的模型分数处于数值下限，并非缺项。"
                else:
                    status = "该标签提供了模型分数，请查看结果分数栏。"
                return {
                    **item,
                    "text": status
                    + LOCAL_SCORE_LIMITATION,
                }

            return {
                "items": [explain_score(item) for item in items],
                "source": "local_rules",
                "provider": "local",
                "model": "deterministic-score-v1",
                "prompt_version": "not-applicable",
            }
        payload = explanation_request(prior["evidence"]["items"])
        return {
            "items": [
                {**item, "text": "合成测试替身：仅用于验证引用与数值，不提供医学解释。"}
                for item in payload["evidence"]
            ],
            "source": "synthetic_stub",
            "provider": "local-test",
            "model": "synthetic-explainer-v1",
            "prompt_version": "synthetic-v1",
        }
    if name == "check":
        return {
            "issues": check_explanations(
                prior["evidence"]["items"], prior["explanation"]["items"], locate_conflicts=True
            ),
            "version": "reference-score-check-v1",
        }
    raise StageFailure("unsupported_stage")


def execute_run(
    engine, run_id, explanation_service: ExplanationService | None = None,
    generation_services: GenerationServices | None = None, session_hash: str | None = None,
):
    with (
        execution_lock(engine, run_id) as acquired,
        execution_slot(engine) if acquired else nullcontext(),
    ):
        if not acquired:
            return
        with engine.begin() as conn:
            changed = conn.execute(
                text(
                    "UPDATE vision_research_runs SET status='running',updated_at=now() WHERE id=:id AND status='queued' RETURNING id"
                ),
                {"id": run_id},
            ).first()
            if not changed:
                return
            row = dict(
                conn.execute(
                    text(
                        "SELECT i.* FROM vision_research_runs r JOIN vision_image_records rec ON rec.id=r.record_id AND rec.owner_id=r.owner_id JOIN vision_image_inputs i ON i.id=rec.input_id AND i.owner_id=r.owner_id WHERE r.id=:id"
                    ),
                    {"id": run_id},
                )
                .mappings()
                .one()
            )
        prior = {}
        for name in STAGES:
            with engine.begin() as conn:
                stage = (
                    conn.execute(
                        text(
                            "SELECT status,result FROM vision_research_stages WHERE run_id=:id AND name=:name FOR UPDATE"
                        ),
                        {"id": run_id, "name": name},
                    )
                    .mappings()
                    .one()
                )
                if stage["status"] == "succeeded":
                    prior[name] = stage["result"]
                    continue
                attempt = uuid.uuid4()
                conn.execute(
                    text(
                        "INSERT INTO vision_research_attempts(id,run_id,stage_name,status) VALUES (:attempt,:id,:name,'running')"
                    ),
                    {"attempt": attempt, "id": run_id, "name": name},
                )
                conn.execute(
                    text(
                        "UPDATE vision_research_stages SET status='running',current_attempt_id=:attempt,error_code=NULL,updated_at=now() WHERE run_id=:id AND name=:name"
                    ),
                    {"attempt": attempt, "id": run_id, "name": name},
                )
            try:
                result = run_stage(
                    name,
                    row,
                    prior,
                    explanation_service=explanation_service,
                    run_id=run_id,
                )
                if name == "check":
                    if generation_services is None:
                        generated = overview_generation(None, row["owner_id"], run_id, prior["evidence"]["items"])
                    else:
                        with engine.begin() as conn:
                            permitted_session = active_generation_session(conn, row["owner_id"], session_hash)
                        generated = (
                            overview_generation(generation_services, row["owner_id"], run_id, prior["evidence"]["items"])
                            if permitted_session else {"status": "fallback", "reason": "not_authorized"}
                        )
                        if generated["status"] == "generated":
                            with engine.begin() as conn:
                                if not active_generation_session(conn, row["owner_id"], session_hash):
                                    generated = {"status": "fallback", "reason": "source_changed"}
                    result["overview_generation"] = generated
                with engine.begin() as conn:
                    if name == "evidence":
                        conn.execute(
                            text(
                                "INSERT INTO vision_research_evidence(run_id,input_sha256,saved_sha256,model_version,preprocessing_version,is_synthetic,items) VALUES (:id,:input,:saved,:model,:prep,:synthetic,CAST(:items AS jsonb))"
                            ),
                            {
                                "id": run_id,
                                "input": row["input_sha256"],
                                "saved": row["saved_sha256"],
                                "model": prior["cv"]["model"],
                                "prep": prior["cv"]["preprocessing"],
                                "synthetic": prior["prepare"]["synthetic"],
                                "items": json.dumps(
                                    result["items"], ensure_ascii=False
                                ),
                            },
                        )
                    updated = conn.execute(
                        text(
                            "UPDATE vision_research_stages SET status='succeeded',result=CAST(:result AS jsonb),updated_at=now() WHERE run_id=:id AND name=:name AND current_attempt_id=:attempt AND status='running' RETURNING name"
                        ),
                        {
                            "id": run_id,
                            "name": name,
                            "attempt": attempt,
                            "result": json.dumps(result, ensure_ascii=False),
                        },
                    ).first()
                    if not updated:
                        raise StageFailure("stale_attempt")
                    conn.execute(
                        text(
                            "UPDATE vision_research_attempts SET status='succeeded',finished_at=now() WHERE id=:attempt AND status='running'"
                        ),
                        {"attempt": attempt},
                    )
                prior[name] = result
            except Exception as exc:  # noqa: BLE001 - persist unexpected stage failures safely
                code = (
                    exc.code
                    if isinstance(exc, StageFailure)
                    else ("timeout" if isinstance(exc, TimeoutError) else "stage_error")
                )
                with engine.begin() as conn:
                    updated = conn.execute(
                        text(
                            "UPDATE vision_research_stages SET status='failed',error_code=:code,updated_at=now() WHERE run_id=:id AND name=:name AND current_attempt_id=:attempt AND status='running' RETURNING name"
                        ),
                        {"id": run_id, "name": name, "attempt": attempt, "code": code},
                    ).first()
                    if updated:
                        conn.execute(
                            text(
                                "UPDATE vision_research_attempts SET status='failed',finished_at=now(),error_code=:code WHERE id=:attempt AND status='running'"
                            ),
                            {"attempt": attempt, "code": code},
                        )
                        conn.execute(
                            text(
                                "UPDATE vision_research_runs SET status='failed',updated_at=now() WHERE id=:id AND status='running'"
                            ),
                            {"id": run_id},
                        )
                return
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE vision_research_runs SET status='succeeded',updated_at=now() WHERE id=:id AND status='running'"
                ),
                {"id": run_id},
            )


def get_owned(conn, run_id, user_id):
    row = (
        conn.execute(
            text(
                "SELECT id,record_id,status,created_at,updated_at,run_number FROM vision_research_runs WHERE id=:id AND owner_id=:owner"
            ),
            {"id": run_id, "owner": user_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise HTTPException(404, "运行不存在或无权访问")
    return row


def serialize(conn, row):
    run_id = row["id"]
    stages = (
        conn.execute(
            text(
                "SELECT name,status,error_code,result FROM vision_research_stages WHERE run_id=:id ORDER BY position"
            ),
            {"id": run_id},
        )
        .mappings()
        .all()
    )
    evidence = (
        conn.execute(
            text(
                "SELECT input_sha256,saved_sha256,model_version,preprocessing_version,is_synthetic,items,created_at FROM vision_research_evidence WHERE run_id=:id"
            ),
            {"id": run_id},
        )
        .mappings()
        .first()
    )
    overview = None
    reading = None
    evidence_source = None
    if evidence:
        source = conn.execute(
            text("""
                SELECT i.source_kind, i.source_label, i.input_sha256, i.saved_sha256
                FROM vision_image_records r
                JOIN vision_image_inputs i ON i.id = r.input_id AND i.owner_id = r.owner_id
                WHERE r.id = :record
            """),
            {"record": row["record_id"]},
        ).mappings().one()
        check_stage = next((stage for stage in stages if stage["name"] == "check"), None)
        check = check_stage["result"] if check_stage else None
        explanation = next((stage["result"] for stage in stages if stage["name"] == "explanation"), None)
        overview = result_overview(run_id, source["source_kind"], evidence)
        if overview and check and check.get("overview_generation"):
            overview["generation"] = check["overview_generation"]
        reading = result_reading(
            evidence["items"], explanation, overview,
            check if check_stage and check_stage["status"] == "succeeded" else None,
        )
        evidence_source = {
            "kind": source["source_kind"],
            "label": source["source_label"],
            "matches_evidence": all(
                source[key] and source[key] == evidence[key]
                for key in ("input_sha256", "saved_sha256")
            ),
        }
    learning = overview["sample"] if overview else None
    return {
        "id": str(run_id),
        "record_id": str(row["record_id"]),
        "run_number": row["run_number"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "stages": [dict(s) for s in stages],
        "evidence": dict(evidence) if evidence else None,
        "explanation_focus": explanation_focus(evidence["items"]) if evidence else None,
        "explanation_selection": explanation_selection(evidence["items"]) if evidence else None,
        **({"evidence_source": evidence_source} if evidence_source else {}),
        **({"result_overview": overview} if overview else {}),
        **({"sample_learning": learning} if learning else {}),
        **({"result_reading": reading, "reading_digest": digest([overview, reading])} if reading else {}),
    }


class ReanalysisIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_run_id: uuid.UUID
    save_operation_id: uuid.UUID | None = None


def owned_image(conn, record_id, owner, *, lock=False):
    statement = (
        "SELECT id FROM vision_image_records WHERE id=:id AND owner_id=:owner"
        + (" FOR UPDATE" if lock else "")
    )
    if conn.execute(text(statement), {"id": record_id, "owner": owner}).first() is None:
        raise HTTPException(404, "记录不存在或无权访问")


def current_run(conn, record_id, owner):
    return conn.execute(text("""
        SELECT id, run_number, status FROM vision_research_runs
        WHERE record_id=:record AND owner_id=:owner ORDER BY run_number DESC LIMIT 1
    """), {"record": record_id, "owner": owner}).mappings().first()


def require_eligible_run_image(conn, record_id, owner):
    key, saved_sha256 = conn.execute(text("""
        SELECT i.storage_key, i.saved_sha256 FROM vision_image_records r
        JOIN vision_image_inputs i ON i.id=r.input_id AND i.owner_id=r.owner_id
        WHERE r.id=:id AND r.owner_id=:owner
    """), {"id": record_id, "owner": owner}).one()
    try:
        require_research_bit_depth(verified_private_image(private_file(key), saved_sha256))
    except UnsupportedImageDepth as exc:
        raise HTTPException(415, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(503, "图片不可用") from exc


def create_queued_run(conn, record_id, owner, number):
    require_eligible_run_image(conn, record_id, owner)
    run_id = uuid.uuid4()
    conn.execute(text("""
        INSERT INTO vision_research_runs(id,record_id,owner_id,status,run_number)
        VALUES(:id,:record,:owner,'queued',:number)
    """), {"id": run_id, "record": record_id, "owner": owner, "number": number})
    conn.execute(text("""
        INSERT INTO vision_research_stages(run_id,name,position,status)
        VALUES(:id,:name,:position,'queued')
    """), [{"id": run_id, "name": name, "position": i} for i, name in enumerate(STAGES)])
    return run_id


def dispatch(request, background, run_id):
    background.add_task(
        execute_run, request.app.state.engine, run_id, request.app.state.explanation_service,
        request.app.state.generation_services, session_digest(request.cookies[COOKIE]),
    )


@router.post("/image-records/{record_id}/run")
def start(record_id: uuid.UUID, request: Request, background: BackgroundTasks):
    require_origin(request)
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            owned_image(conn, record_id, user["id"], lock=True)
            existing = current_run(conn, record_id, user["id"])
            if existing:
                return {"id": str(existing["id"])}
            admit(conn)
            run_id = create_queued_run(conn, record_id, user["id"], 1)
        dispatch(request, background, run_id)
        return {"id": str(run_id)}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "运行服务暂不可用") from exc


@router.get("/image-records/{record_id}/run")
def record_run(record_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            owned_image(conn, record_id, user["id"])
            run = current_run(conn, record_id, user["id"])
            return {"id": str(run["id"]) if run else None}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "运行服务暂不可用") from exc


@router.get("/image-records/{record_id}/runs")
def record_runs(record_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            owned_image(conn, record_id, user["id"])
            rows = conn.execute(text("""
                SELECT r.id, r.run_number, r.status, r.created_at,
                    (SELECT count(*) FROM vision_revisions v WHERE v.run_id=r.id AND v.owner_id=r.owner_id) AS version_count
                FROM vision_research_runs r WHERE r.record_id=:id AND r.owner_id=:owner
                ORDER BY r.run_number DESC
            """), {"id": record_id, "owner": user["id"]}).mappings().all()
            return {"items": [dict(row) for row in rows], "current_id": rows[0]["id"] if rows else None}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "运行历史暂不可用") from exc


def operation(conn, owner, key):
    return conn.execute(text("""
        SELECT o.record_id, o.run_id, o.intent, r.run_number
        FROM vision_reanalysis_operations o JOIN vision_research_runs r ON r.id=o.run_id
        WHERE o.owner_id=:owner AND o.request_id=:key
    """), {"owner": owner, "key": key}).mappings().first()


@router.post("/image-records/{record_id}/runs")
def reanalyze(
    record_id: uuid.UUID,
    request: Request,
    background: BackgroundTasks,
    body: ReanalysisIntent,
    idempotency_key: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    require_origin(request)
    owner = current(request)["id"]
    intent = body.model_dump(mode="json")
    try:
        with request.app.state.engine.begin() as conn:
            # Bind each operation key to one intention across all records of this account.
            conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 16))"),
                         {"key": f"{owner}:{idempotency_key}"})
            owned_image(conn, record_id, owner, lock=True)
            prior = operation(conn, owner, idempotency_key)
            if prior:
                if prior["record_id"] != record_id or prior["intent"] != intent:
                    raise HTTPException(409, "此发起标识已经用于不同操作")
                return {"id": prior["run_id"], "run_number": prior["run_number"]}
            run = current_run(conn, record_id, owner)
            if not run or run["id"] != body.expected_run_id:
                raise HTTPException(409, "当前运行已变化，请返回记录刷新")
            if conn.execute(text("""
                SELECT EXISTS(SELECT 1 FROM vision_research_runs
                              WHERE record_id=:record AND owner_id=:owner AND status IN ('queued','running'))
            """), {"record": record_id, "owner": owner}).scalar_one():
                raise HTTPException(409, "本记录仍有运行正在处理")
            draft_stamp = reanalysis_draft_stamp(conn, run["id"], owner)
            if body.save_operation_id:
                saved = conn.execute(text("""
                    SELECT receipt FROM vision_revision_operations
                    WHERE run_id=:run AND owner_id=:owner AND operation_id=:op AND http_status IN (200,201)
                """), {"run":run["id"],"owner":owner,"op":body.save_operation_id}).scalar_one_or_none()
                head = conn.execute(text("""
                    SELECT id FROM vision_revisions WHERE run_id=:run AND owner_id=:owner
                    ORDER BY number DESC LIMIT 1
                """), {"run":run["id"],"owner":owner}).scalar_one_or_none()
                saved_head = (saved.get("revision") or {}).get("id") if saved else None
                if not saved or saved.get("reanalysis_draft") != draft_stamp or saved_head != (str(head) if head else None):
                    raise HTTPException(409, "保存结果不属于当前草稿或正式版本已变化")
            elif draft_stamp["revision"]:
                raise HTTPException(409, "原运行草稿尚未处理或已变化")
            number = run["run_number"] + 1
            run_id = create_queued_run(conn, record_id, owner, number)
            conn.execute(text("""
                INSERT INTO vision_reanalysis_operations(owner_id,request_id,record_id,previous_run_id,run_id,intent)
                VALUES(:owner,:key,:record,:previous,:run,CAST(:intent AS jsonb))
            """), {"owner": owner, "key": idempotency_key, "record": record_id,
                   "previous": run["id"], "run": run_id, "intent": json.dumps(intent)})
        dispatch(request, background, run_id)
        return {"id": run_id, "run_number": number}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "运行服务暂不可用") from exc


@router.get("/image-records/{record_id}/runs/operations/{request_id}")
def lookup_reanalysis(record_id: uuid.UUID, request_id: uuid.UUID, request: Request):
    owner = current(request)["id"]
    try:
        with request.app.state.engine.connect() as conn:
            owned_image(conn, record_id, owner)
            entry = operation(conn, owner, request_id)
            if entry and entry["record_id"] != record_id:
                raise HTTPException(404, "发起操作不存在")
            return {"lookup": "resolved", "id": entry["run_id"], "run_number": entry["run_number"]} if entry else {"lookup": "missing"}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "运行服务暂不可用") from exc


@router.get("/research-runs/{run_id}")
def show(run_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            owned = get_owned(conn, run_id, user["id"])
            status = owned["status"]
        if status == "running":
            recover_run(request.app.state.engine, run_id)
        with request.app.state.engine.connect() as conn:
            return serialize(conn, get_owned(conn, run_id, user["id"]))
    except SQLAlchemyError as exc:
        raise HTTPException(503, "运行服务暂不可用") from exc


def run_image_binding(run_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            row = conn.execute(text("""
                SELECT rec.id AS record_id, i.storage_key, i.width, i.height, i.source_kind,
                    i.input_sha256, i.saved_sha256, e.input_sha256 AS evidence_input,
                    e.saved_sha256 AS evidence_saved, e.is_synthetic, e.items AS evidence_items
                FROM vision_research_runs r
                JOIN vision_image_records rec ON rec.id=r.record_id AND rec.owner_id=r.owner_id
                JOIN vision_image_inputs i ON i.id=rec.input_id AND i.owner_id=r.owner_id
                LEFT JOIN vision_research_evidence e ON e.run_id=r.id
                WHERE r.id=:run AND r.owner_id=:owner
            """), {"run": run_id, "owner": user["id"]}).mappings().first()
            if row is None:
                raise HTTPException(404, "运行不存在或无权访问")
            return row
    except SQLAlchemyError as exc:
        raise HTTPException(503, "影像服务暂不可用") from exc


@router.get("/research-runs/{run_id}/original")
def run_original(run_id: uuid.UUID, request: Request) -> Response:
    row = run_image_binding(run_id, request)
    if row["evidence_saved"] is not None and (
        row["evidence_saved"] != row["saved_sha256"] or row["evidence_input"] != row["input_sha256"]
    ):
        raise HTTPException(409, "运行证据与保存影像不匹配")
    try:
        image = private_file(row["storage_key"]).read_bytes()
    except OSError as exc:
        raise HTTPException(404, "图片不可用") from exc
    if hashlib.sha256(image).hexdigest() != row["saved_sha256"]:
        raise HTTPException(404, "图片不可用")
    return Response(image, media_type="image/png", headers={
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Vision-Run": str(run_id),
        "X-Vision-Record": str(row["record_id"]),
        "X-Vision-Image-SHA256": row["saved_sha256"],
    })


@router.get("/research-runs/{run_id}/image-regions")
def run_regions(run_id: uuid.UUID, request: Request) -> dict:
    row = run_image_binding(run_id, request)
    return {
        "run_id": str(run_id),
        "record_id": str(row["record_id"]),
        "catalog": regions_for_image(row, local=os.environ.get("VISION_LOCAL_HTTP") == "1"),
    }


@router.post("/research-runs/{run_id}/retry")
def retry(
    run_id: uuid.UUID,
    request: Request,
    background: BackgroundTasks,
    idempotency_key: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
):
    require_origin(request)
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            existing = get_owned(conn, run_id, user["id"])
            owned_image(conn, existing["record_id"], user["id"], lock=True)
            row = (
                conn.execute(
                    text(
                        "SELECT status FROM vision_research_runs WHERE id=:id AND owner_id=:owner FOR UPDATE"
                    ),
                    {"id": run_id, "owner": user["id"]},
                )
                .mappings()
                .first()
            )
            if not row:
                raise HTTPException(404, "运行不存在或无权访问")
            exists = conn.execute(
                text(
                    "SELECT 1 FROM vision_research_retry_keys WHERE run_id=:id AND request_id=:key"
                ),
                {"id": run_id, "key": idempotency_key},
            ).first()
            if exists:
                return {"id": str(run_id)}
            if row["status"] in ("failed", "interrupted"):
                admit(conn)
                require_eligible_run_image(conn, existing["record_id"], user["id"])
            conn.execute(
                text(
                    "INSERT INTO vision_research_retry_keys(run_id,request_id) VALUES(:id,:key)"
                ),
                {"id": run_id, "key": idempotency_key},
            )
            if row["status"] in ("failed", "interrupted"):
                if conn.execute(text("""
                    SELECT EXISTS(SELECT 1 FROM vision_research_runs
                                  WHERE record_id=:record AND id<>:run AND status IN ('queued','running'))
                """), {"record": existing["record_id"], "run": run_id}).scalar_one():
                    raise HTTPException(409, "本记录仍有其他运行正在处理")
                conn.execute(
                    text(
                        "UPDATE vision_research_runs SET status='queued',updated_at=now() WHERE id=:id"
                    ),
                    {"id": run_id},
                )
                background.add_task(
                    execute_run,
                    request.app.state.engine,
                    run_id,
                    request.app.state.explanation_service,
                    request.app.state.generation_services, session_digest(request.cookies[COOKIE]),
                )
        return {"id": str(run_id)}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "运行服务暂不可用") from exc
