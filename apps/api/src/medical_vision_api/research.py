"""Owner-scoped research runs; external explanation is disabled by default."""

import hashlib
import json
import os
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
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
from .identity import current, require_origin
from .image_routes import private_file
from .run_contract import check_explanations, evidence_items, explanation_request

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
            path = private_file(row["storage_key"])
            if hashlib.sha256(path.read_bytes()).hexdigest() != row["saved_sha256"]:
                raise StageFailure("image_unavailable")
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
            raise StageFailure("cv_unavailable") from exc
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
                    + "这是未经校准的研究模型分数，不代表患病概率、判断把握或病情严重程度；低分也不能排除疾病。",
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
                prior["evidence"]["items"], prior["explanation"]["items"]
            ),
            "version": "reference-score-check-v1",
        }
    raise StageFailure("unsupported_stage")


def execute_run(engine, run_id, explanation_service: ExplanationService | None = None):
    with execution_lock(engine, run_id) as acquired:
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
                "SELECT id,record_id,status,created_at,updated_at FROM vision_research_runs WHERE id=:id AND owner_id=:owner"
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
    return {
        "id": str(run_id),
        "record_id": str(row["record_id"]),
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "stages": [dict(s) for s in stages],
        "evidence": dict(evidence) if evidence else None,
    }


@router.post("/image-records/{record_id}/run")
def start(record_id: uuid.UUID, request: Request, background: BackgroundTasks):
    require_origin(request)
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            record = conn.execute(
                text(
                    "SELECT id FROM vision_image_records WHERE id=:id AND owner_id=:owner FOR UPDATE"
                ),
                {"id": record_id, "owner": user["id"]},
            ).first()
            if not record:
                raise HTTPException(404, "记录不存在或无权访问")
            existing = conn.execute(
                text("SELECT id FROM vision_research_runs WHERE record_id=:id"),
                {"id": record_id},
            ).scalar_one_or_none()
            if existing:
                return {"id": str(existing)}
            run_id = uuid.uuid4()
            conn.execute(
                text(
                    "INSERT INTO vision_research_runs(id,record_id,owner_id,status) VALUES(:id,:record,:owner,'queued')"
                ),
                {"id": run_id, "record": record_id, "owner": user["id"]},
            )
            for i, name in enumerate(STAGES):
                conn.execute(
                    text(
                        "INSERT INTO vision_research_stages(run_id,name,position,status) VALUES(:id,:name,:position,'queued')"
                    ),
                    {"id": run_id, "name": name, "position": i},
                )
        background.add_task(
            execute_run,
            request.app.state.engine,
            run_id,
            request.app.state.explanation_service,
        )
        return {"id": str(run_id)}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "运行服务暂不可用") from exc


@router.get("/image-records/{record_id}/run")
def record_run(record_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            if not conn.execute(
                text(
                    "SELECT id FROM vision_image_records WHERE id=:id AND owner_id=:owner"
                ),
                {"id": record_id, "owner": user["id"]},
            ).first():
                raise HTTPException(404, "记录不存在或无权访问")
            run_id = conn.execute(
                text(
                    "SELECT id FROM vision_research_runs WHERE record_id=:id AND owner_id=:owner"
                ),
                {"id": record_id, "owner": user["id"]},
            ).scalar_one_or_none()
            return {"id": str(run_id) if run_id else None}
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
            conn.execute(
                text(
                    "INSERT INTO vision_research_retry_keys(run_id,request_id) VALUES(:id,:key)"
                ),
                {"id": run_id, "key": idempotency_key},
            )
            if row["status"] in ("failed", "interrupted"):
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
                )
        return {"id": str(run_id)}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "运行服务暂不可用") from exc
