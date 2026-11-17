"""Explicitly enabled local operator app; ordinary create_app never mounts it."""

import asyncio
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .identity import current, require_origin
from .main import create_app
from .research import get_owned
from .v10_bailian_contract import TRIAL_KEY, ContractError
from .v10_bailian_once import Config, safe_record, submit_once

router = APIRouter(prefix="/api")


@router.get("/research-runs/{run_id}/v10-bailian-attempt")
def status(run_id: uuid.UUID, request: Request) -> dict:
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            get_owned(conn, run_id, user["id"])
            row = (
                conn.execute(
                    text(
                        "SELECT status,error_code,catalog_sha256,model,prompt_version,response_sha256,provider_http_status FROM vision_v10_bailian_attempts WHERE trial_key=:trial AND run_id=:run AND owner_id=:owner"
                    ),
                    {"trial": TRIAL_KEY, "run": run_id, "owner": user["id"]},
                )
                .mappings()
                .first()
            )
    except SQLAlchemyError as exc:
        raise HTTPException(503, "联调记录不可用") from exc
    return {"status": "not_started"} if row is None else safe_record(row)


@router.post("/research-runs/{run_id}/v10-bailian-attempt")
async def start(run_id: uuid.UUID, request: Request) -> dict:
    require_origin(request)
    user = current(request)
    if (await request.body()).strip() not in (b"", b"{}"):
        raise HTTPException(422, "不接受自定义载荷")
    try:
        return await asyncio.to_thread(
            submit_once,
            request.app.state.engine,
            owner_id=user["id"],
            run_id=run_id,
            config=Config(
                base_url=os.environ.get("VISION_V10_BAILIAN_BASE_URL", ""),
                model=os.environ.get("VISION_V10_BAILIAN_MODEL", ""),
                key_file=Path(os.environ.get("VISION_V10_BAILIAN_KEY_FILE", "")),
            ),
            transport=getattr(request.app.state, "v10_bailian_transport", None),
        )
    except ContractError as exc:
        code = str(exc)
        if code == "run_unavailable":
            raise HTTPException(404, "运行不存在或无权访问") from None
        if code == "trial_already_claimed":
            raise HTTPException(409, "首笔联调已登记") from None
        raise HTTPException(422, {"code": code}) from None
    except SQLAlchemyError as exc:
        raise HTTPException(503, "联调记录不可用") from exc


def create_bailian_operator_app():
    if (
        os.environ.get("VISION_V10_BAILIAN_OPERATOR") != "1"
        or os.environ.get("VISION_LOCAL_HTTP") != "1"
        or os.environ.get("VISION_TRUSTED_ORIGIN") != "http://127.0.0.1:15173"
    ):
        raise ValueError("explicit local operator mode required")
    if any(
        os.environ.get(key)
        for key in (
            "VISION_V03_TEST_IMAGE_HASHES",
            "VISION_V03_TEST_FAIL_STAGE",
            "VISION_V03_INTEGRATION_URL",
            "VISION_REVIEW_REAL",
        )
    ):
        raise ValueError("operator mode rejects acceptance flags")
    database = make_url(Settings.from_env().database_url)
    if (database.host, database.port, database.database, database.username) != (
        "127.0.0.1",
        15567,
        "vision_app",
        "vision_app",
    ):
        raise ValueError("dedicated local trial database required")
    app = create_app()
    app.include_router(router)
    return app
