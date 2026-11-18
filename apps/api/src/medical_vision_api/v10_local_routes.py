"""Owner-scoped validation of the explicit V10 local stub, never a model call."""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .identity import current, require_origin
from .knowledge_retrieval import retrieve_by_label
from .research import get_owned
from .review_drafts import digest
from .run_contract import LABELS
from .v10_local_explanation import make_stub, validate_stub

router = APIRouter(prefix="/api")


class LocalCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    focus: str
    candidate: dict[str, Any]


@router.get("/research-runs/{run_id}/v10-local-knowledge/{reference}")
def local_knowledge(
    run_id: uuid.UUID, reference: str, catalog_sha256: str, request: Request
) -> dict:
    user = current(request)
    if reference not in {f"E{i}" for i in range(1, 6)}:
        raise HTTPException(404, "条目不存在")
    try:
        with request.app.state.engine.connect() as conn:
            get_owned(conn, run_id, user["id"])
    except SQLAlchemyError as exc:
        raise HTTPException(503, "知识服务暂不可用") from exc
    found = retrieve_by_label(LABELS[int(reference[1:]) - 1])
    if found["status"] == "read_failed":
        raise HTTPException(503, {"code": "read_failed"})
    if found["status"] == "no_match":
        raise HTTPException(404, {"code": "not_found"})
    if found["catalog_sha256"] != catalog_sha256:
        raise HTTPException(409, {"code": "version_changed"})
    entry = found["entries"][0]
    visible = {
        "reference": reference,
        "label": entry["label"],
        "concept": entry["concept"]["text"],
        "limitation": entry["limitation"],
        "excerpt": entry["excerpt"]["text"],
        **entry["source"],
    }
    return {**visible, "display_sha256": digest(visible)}


@router.get("/research-runs/{run_id}/v10-local-explanation")
def local_explanation(run_id: uuid.UUID, request: Request) -> dict:
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            get_owned(conn, run_id, user["id"])
            items = conn.execute(
                text("SELECT items FROM vision_research_evidence WHERE run_id=:run"),
                {"run": run_id},
            ).scalar_one_or_none()
    except SQLAlchemyError as exc:
        raise HTTPException(503, "本地解释暂不可用") from exc
    if items is None:
        raise HTTPException(409, "证据尚不可用")
    try:
        results = []
        for index, label in enumerate(LABELS, 1):
            found = retrieve_by_label(label)
            value = make_stub(str(run_id), items, f"E{index}", found)
            if validate_stub(
                value,
                run_id=str(run_id),
                evidence=items,
                focus=f"E{index}",
                retrieval=found,
            ):
                raise ValueError("local explanation validation failed")
            results.append(value)
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(503, "本地解释生成失败") from exc
    return {"run_id": str(run_id), "source": "v10_local_stub", "items": results}


@router.post("/research-runs/{run_id}/v10-local-check")
def check_local(run_id: uuid.UUID, body: LocalCheck, request: Request) -> dict:
    require_origin(request)
    user = current(request)
    if body.focus not in {f"E{i}" for i in range(1, 6)}:
        raise HTTPException(422, "无效的证据引用")
    try:
        with request.app.state.engine.connect() as conn:
            get_owned(conn, run_id, user["id"])
            items = conn.execute(
                text("SELECT items FROM vision_research_evidence WHERE run_id=:run"),
                {"run": run_id},
            ).scalar_one_or_none()
    except SQLAlchemyError as exc:
        raise HTTPException(503, "本地核对暂不可用") from exc
    if items is None:
        raise HTTPException(409, "证据尚不可用")
    label = LABELS[int(body.focus[1:]) - 1]
    retrieval = retrieve_by_label(label)
    issues = validate_stub(
        body.candidate,
        run_id=str(run_id),
        evidence=items,
        focus=body.focus,
        retrieval=retrieval,
    )
    if issues:
        raise HTTPException(422, {"code": "local_check_failed", "issues": issues})
    return {"status": "valid", "source": "v10_local_stub"}
