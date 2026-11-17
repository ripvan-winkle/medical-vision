"""Separately enabled synthetic trial operator; no route on the ordinary app."""

import asyncio
import json
import os
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .explainer import ExplainerError, validate_url
from .identity import current, require_origin
from .v10_bailian_contract import ContractError
from .v10_bailian_once import read_key
from .v10_trial_contract import (
    SCOPE_SHA256,
    build_body,
    case_data,
    validate_trial_output,
    verify_body,
)

router = APIRouter(prefix="/api")
SOURCES = {
    "V10-A04": (
        "Dana Belde, Mattias Kettner, Michael J Thali, Rahel A Kubik-Huch, André Euler, Tilo Niemann. Systematic review and comparison of measurement methods for determining the cardiothoracic ratio (CTR) on chest X-rays with subsequent validation using chest CT. Medicine 2025;104(40):e45062",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC12499798/",
        "CC BY 4.0",
        "https://creativecommons.org/licenses/by/4.0/",
        "2025-10-03 · Introduction",
    ),
    "V10-A07": (
        "National Heart, Lung, and Blood Institute; National Institutes of Health; U.S. Department of Health and Human Services",
        "https://www.nhlbi.nih.gov/health/pleural-disorders/types",
        "NHLBI reuse policy",
        "https://www.nhlbi.nih.gov/about/contact/trademark-branding-and-logo",
        "What is pleural effusion? · definition",
    ),
    "V10-A10": (
        "National Cancer Institute, Dictionary of Cancer Terms: pneumothorax",
        "https://www.cancer.gov/publications/dictionaries/cancer-terms/def/pneumothorax",
        "NCI reuse policy",
        "https://www.cancer.gov/policies/copyright-reuse",
        "NCI Dictionary of Cancer Terms · pneumothorax definition",
    ),
    "V10-A13": (
        "National Cancer Institute, Dictionary of Cancer Terms: mass",
        "https://www.cancer.gov/publications/dictionaries/cancer-terms/def/mass",
        "NCI reuse policy",
        "https://www.cancer.gov/policies/copyright-reuse",
        "NCI Dictionary of Cancer Terms · mass definition",
    ),
}


def submit_trial(engine, owner_id, run_id, config, transport=None):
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
    # A01 is blocked in case_data even if a new database lacks the old ledger.
    payload = case_data(case, row["items"], row["is_synthetic"])
    try:
        endpoint = validate_url(config["base_url"])
    except (ExplainerError, ValueError) as exc:
        raise ContractError("invalid_endpoint") from exc
    key = read_key(Path(config["key_file"]))
    body = build_body(payload)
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
            "POST", endpoint, headers={"Authorization": "Bearer " + key}, json=body
        )
        verify_body(request.content, case, row["items"], row["is_synthetic"])
        with engine.begin() as conn:
            inserted = conn.execute(
                text(
                    "INSERT INTO vision_v10_explanation_trials(case_id,run_id,owner_id,focus,knowledge_id,corpus_sha256,source_snapshot,result_origin,status) VALUES(:case,:run,:owner,:focus,:knowledge,:sha,CAST(:source AS jsonb),:origin,'inflight') ON CONFLICT DO NOTHING RETURNING case_id"
                ),
                {
                    "case": case,
                    "run": run_id,
                    "owner": owner_id,
                    "focus": payload["evidence"][0]["reference"],
                    "knowledge": payload["knowledge"][0]["reference"],
                    "sha": SCOPE_SHA256,
                    "source": json.dumps(source, ensure_ascii=False),
                    "origin": "synthetic_mock" if transport is not None else "trial_provider",
                },
            ).first()
            if not inserted:
                previous = conn.execute(
                    text(
                        "SELECT status FROM vision_v10_explanation_trials WHERE case_id=:case AND run_id=:run AND owner_id=:owner"
                    ),
                    {"case": case, "run": run_id, "owner": owner_id},
                ).scalar_one_or_none()
                if previous is None:
                    raise ContractError("trial_already_claimed")
                return {"sent": False, "status": previous}
        status, output, http_status = "unknown", None, None
        try:
            response = client.send(request)
            http_status = response.status_code
            if http_status != 200:
                status = "provider_error"
            else:
                try:
                    value = validate_trial_output(response.json(), case)
                    output = value["text"]
                    status = "pending_review"
                except (ContractError, ValueError):
                    status = "invalid_response"
        except httpx.HTTPError:
            pass
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE vision_v10_explanation_trials SET status=:status,output_text=:output,provider_http_status=:http,finished_at=now() WHERE case_id=:case AND run_id=:run AND owner_id=:owner AND status='inflight'"
                ),
                {
                    "status": status,
                    "output": output,
                    "http": http_status,
                    "case": case,
                    "run": run_id,
                    "owner": owner_id,
                },
            )
    return {"sent": True, "status": status, "provider_http_status": http_status}


@router.post("/research-runs/{run_id}/v10-trial-explanations")
async def start(run_id: uuid.UUID, request: Request) -> dict:
    require_origin(request)
    user = current(request)
    if (await request.body()).strip() not in (b"", b"{}"):
        raise HTTPException(422, "不接受自定义载荷")
    try:
        return await asyncio.to_thread(
            submit_trial,
            request.app.state.engine,
            user["id"],
            run_id,
            {
                "base_url": os.environ.get("VISION_V10_BAILIAN_BASE_URL", ""),
                "key_file": os.environ.get("VISION_V10_BAILIAN_KEY_FILE", ""),
            },
            getattr(request.app.state, "v10_trial_transport", None),
        )
    except ContractError as exc:
        raise HTTPException(
            404 if str(exc) == "run_unavailable" else 422, {"code": str(exc)}
        ) from None
    except SQLAlchemyError as exc:
        raise HTTPException(503, "联调记录不可用") from exc


def create_trial_operator_app():
    raise ValueError("legacy trial operator disabled; use knowledge-only v2")
