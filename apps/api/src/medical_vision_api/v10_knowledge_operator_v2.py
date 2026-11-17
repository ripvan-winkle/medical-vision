"""Explicit v2 operator. Ordinary app only exposes redacted reads."""

import asyncio
import hashlib
import json
import os
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .explainer import ExplainerError, validate_url
from .identity import current, require_origin
from .main import create_app
from .v10_bailian_contract import ContractError
from .v10_bailian_once import read_key
from .v10_knowledge_contract_v2 import (
    VERSION,
    approved_data,
    build_body,
    validate_output,
    verify_body,
)
from .v10_trial_contract import CASES, SCOPE_SHA256
from .v10_trial_operator import SOURCES

router = APIRouter(prefix="/api")
ALLOWED_CASES = frozenset({"V10-A04", "V10-A07", "V10-A10", "V10-A13"})


def submit_v2(engine, owner_id, run_id, config, transport=None):
    with engine.connect() as conn:
        row = (
            conn.execute(
                text(
                    "SELECT b.case_id,e.items,e.is_synthetic FROM vision_v10_trial_bindings b JOIN vision_research_runs r ON r.id=b.run_id AND r.owner_id=b.owner_id JOIN vision_research_evidence e ON e.run_id=r.id WHERE b.run_id=:run AND b.owner_id=:owner"
                ),
                {"run": run_id, "owner": owner_id},
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ContractError("run_unavailable")
    case = row["case_id"]
    if config.get("case") not in ALLOWED_CASES or case != config["case"]:
        raise ContractError("case_not_authorized")
    payload = approved_data(case, row["items"], row["is_synthetic"])
    try:
        endpoint = validate_url(config["base_url"])
    except (ExplainerError, ValueError) as exc:
        raise ContractError("invalid_endpoint") from exc
    key = read_key(Path(config["key_file"]))
    attribution, url, license_name, license_url, location = SOURCES[case]
    source = {
        "excerpt": payload["knowledge"][0]["excerpt"],
        "attribution": attribution,
        "url": url,
        "license": license_name,
        "license_url": license_url,
        "location": location,
        "scope_version": "v10-bailian-synthetic-sources-20261118",
    }
    with httpx.Client(
        transport=transport, timeout=30.0, follow_redirects=False, trust_env=False
    ) as client:
        request = client.build_request(
            "POST",
            endpoint,
            headers={"Authorization": "Bearer " + key},
            json=build_body(payload),
        )
        verify_body(request.content, case, row["items"], row["is_synthetic"])
        with engine.begin() as conn:
            inserted = conn.execute(
                text(
                    "INSERT INTO vision_v10_knowledge_attempts_v2(case_id,run_id,owner_id,contract_version,focus,knowledge_id,scope_sha256,source_snapshot,status) SELECT :case,:run,:owner,:version,:focus,:knowledge,:sha,CAST(:source AS jsonb),'inflight' WHERE NOT EXISTS (SELECT 1 FROM vision_v10_knowledge_approved_v2 WHERE case_id=:case) ON CONFLICT DO NOTHING RETURNING case_id"
                ),
                {
                    "case": case,
                    "run": run_id,
                    "owner": owner_id,
                    "version": VERSION,
                    "focus": CASES[case],
                    "knowledge": payload["knowledge"][0]["reference"],
                    "sha": SCOPE_SHA256,
                    "source": json.dumps(source, ensure_ascii=False),
                },
            ).first()
            if not inserted:
                previous = conn.execute(
                    text(
                        "SELECT status FROM vision_v10_knowledge_attempts_v2 WHERE case_id=:case AND run_id=:run AND owner_id=:owner"
                    ),
                    {"case": case, "run": run_id, "owner": owner_id},
                ).scalar_one_or_none()
                if previous is None:
                    approved = conn.execute(
                        text(
                            "SELECT 1 FROM vision_v10_knowledge_approved_v2 WHERE case_id=:case AND run_id=:run AND owner_id=:owner"
                        ),
                        {"case": case, "run": run_id, "owner": owner_id},
                    ).first()
                    if approved:
                        return {"sent": False, "status": "approved"}
                    raise ContractError("trial_already_claimed")
                return {"sent": False, "status": previous}
        status, output, code, digest, http_status = (
            "unknown",
            None,
            "request_unknown",
            None,
            None,
        )
        try:
            response = client.send(request)
            http_status = response.status_code
            digest = hashlib.sha256(response.content).hexdigest()
            if http_status != 200:
                status, code = "provider_error", "provider_error"
            else:
                try:
                    value = validate_output(response.json(), case)
                    status, code, output = (
                        "pending_review",
                        None,
                        value["knowledge_text"],
                    )
                except (ContractError, ValueError) as exc:
                    status = "invalid_response"
                    code = (
                        str(exc)
                        if isinstance(exc, ContractError)
                        else "response_not_json"
                    )
        except httpx.HTTPError:
            pass
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE vision_v10_knowledge_attempts_v2 SET status=:status,error_code=:code,knowledge_text=:output,response_sha256=:digest,provider_http_status=:http,finished_at=now() WHERE case_id=:case AND run_id=:run AND owner_id=:owner AND status='inflight'"
                ),
                {
                    "status": status,
                    "code": code,
                    "output": output,
                    "digest": digest,
                    "http": http_status,
                    "case": case,
                    "run": run_id,
                    "owner": owner_id,
                },
            )
    return {
        "sent": True,
        "status": status,
        "provider_http_status": http_status,
        "error_code": code,
    }


@router.post("/research-runs/{run_id}/v10-trial-explanations")
async def start(run_id: uuid.UUID, request: Request) -> dict:
    require_origin(request)
    user = current(request)
    if (await request.body()).strip() not in (b"", b"{}"):
        raise HTTPException(422, "不接受自定义载荷")
    try:
        return await asyncio.to_thread(
            submit_v2,
            request.app.state.engine,
            user["id"],
            run_id,
            {
                "base_url": os.environ.get("VISION_V10_BAILIAN_BASE_URL", ""),
                "key_file": os.environ.get("VISION_V10_BAILIAN_KEY_FILE", ""),
                "case": request.app.state.v10_knowledge_case,
            },
            getattr(request.app.state, "v10_trial_transport", None),
        )
    except ContractError as exc:
        raise HTTPException(
            404 if str(exc) == "run_unavailable" else 422, {"code": str(exc)}
        ) from None
    except SQLAlchemyError as exc:
        raise HTTPException(503, "联调记录不可用") from exc


def create_knowledge_operator_v2():
    selected_case = os.environ.get("VISION_V10_KNOWLEDGE_CASE", "")
    if selected_case not in ALLOWED_CASES:
        raise ValueError("one approved synthetic case must be selected")
    if (
        os.environ.get("VISION_V10_KNOWLEDGE_OPERATOR_V2") != "1"
        or os.environ.get("VISION_LOCAL_HTTP") != "1"
        or os.environ.get("VISION_TRUSTED_ORIGIN") != "http://127.0.0.1:15173"
    ):
        raise ValueError("explicit local v2 operator mode required")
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
    db = make_url(Settings.from_env().database_url)
    if (db.host, db.port, db.database, db.username) != (
        "127.0.0.1",
        15570,
        "vision_app",
        "vision_app",
    ):
        raise ValueError("dedicated v2 trial database required")
    app = create_app()
    app.state.v10_knowledge_operator_v2 = True
    app.state.v10_knowledge_case = selected_case
    app.include_router(router)
    return app
