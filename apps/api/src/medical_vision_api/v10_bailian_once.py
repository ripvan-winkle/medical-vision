"""Explicit single-trial submission with durable at-most-once admission."""

import hashlib
import json
import os
import stat
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.engine import Engine

from .explainer import ExplainerError, validate_url
from .v10_bailian_contract import (
    BASE_CATALOG_SHA256,
    MODEL,
    PROMPT_VERSION,
    TRIAL_KEY,
    ContractError,
    canonical,
    prepare_data,
    request_body,
    validate_output,
    verify_serialized_body,
)


@dataclass(frozen=True)
class Config:
    base_url: str
    model: str
    key_file: Path = field(repr=False)


def read_key(path: Path) -> str:
    try:
        if not path.is_absolute():
            raise ValueError
        fd = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0),
        )
        try:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077
                or info.st_size > 4096
            ):
                raise ValueError
            with os.fdopen(fd, "r", encoding="utf-8", closefd=False) as stream:
                key = stream.read(4097).strip()
        finally:
            os.close(fd)
        if not key or len(key) > 4096 or any(c in key for c in "\r\n"):
            raise ValueError
        return key
    except (OSError, UnicodeError, ValueError) as exc:
        raise ContractError("key_file_unavailable") from exc


def safe_record(row: Any) -> dict:
    return {
        key: row[key]
        for key in (
            "status",
            "error_code",
            "catalog_sha256",
            "model",
            "prompt_version",
            "response_sha256",
            "provider_http_status",
        )
    }


def submit_once(
    engine: Engine,
    *,
    owner_id: uuid.UUID,
    run_id: uuid.UUID,
    config: Config,
    transport: httpx.BaseTransport | None = None,
) -> dict:
    """Claim a unique trial before sending; uncertain attempts are never retried."""
    if config.model != MODEL:
        raise ContractError("model_not_authorized")
    try:
        endpoint = validate_url(config.base_url)
    except (ExplainerError, ValueError) as exc:
        raise ContractError("invalid_endpoint") from exc
    with engine.connect() as conn:
        row = (
            conn.execute(
                text(
                    "SELECT e.items,e.is_synthetic FROM vision_research_runs r JOIN vision_research_evidence e ON e.run_id=r.id WHERE r.id=:run AND r.owner_id=:owner"
                ),
                {"run": run_id, "owner": owner_id},
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ContractError("run_unavailable")
    payload, evidence_sha = prepare_data(row["items"], row["is_synthetic"])
    key = read_key(config.key_file)
    body = request_body(payload, config.model)
    request_key = hashlib.sha256(
        canonical(
            {
                "run_id": str(run_id),
                "evidence_sha256": evidence_sha,
                "catalog_sha256": BASE_CATALOG_SHA256,
                "model": config.model,
                "prompt_version": PROMPT_VERSION,
            }
        )
    ).hexdigest()
    with httpx.Client(
        transport=transport,
        timeout=httpx.Timeout(30.0),
        follow_redirects=False,
        trust_env=False,
    ) as client:
        request = client.build_request(
            "POST", endpoint, headers={"Authorization": "Bearer " + key}, json=body
        )
        try:
            # Inspect the actual encoded HTTP body, not a separately prepared preview.
            verify_serialized_body(request.content)
            if canonical(json.loads(request.content)) != canonical(body):
                raise ContractError("serialized_body_mismatch")
            transmitted = json.loads(
                json.loads(request.content)["messages"][1]["content"]
            )
            if canonical(transmitted) != canonical(payload):
                raise ContractError("serialized_payload_mismatch")
        except (ValueError, KeyError, TypeError) as exc:
            raise ContractError("serialized_body_invalid") from exc
        with engine.begin() as conn:
            inserted = conn.execute(
                text(
                    "INSERT INTO vision_v10_bailian_attempts(trial_key,request_key,run_id,owner_id,evidence_sha256,catalog_sha256,model,prompt_version,status) VALUES (:trial,:key,:run,:owner,:evidence,:catalog,:model,:prompt,'inflight') ON CONFLICT (trial_key) DO NOTHING RETURNING status"
                ),
                {
                    "trial": TRIAL_KEY,
                    "key": request_key,
                    "run": run_id,
                    "owner": owner_id,
                    "evidence": evidence_sha,
                    "catalog": BASE_CATALOG_SHA256,
                    "model": config.model,
                    "prompt": PROMPT_VERSION,
                },
            ).first()
            if not inserted:
                previous = (
                    conn.execute(
                        text(
                            "SELECT status,error_code,catalog_sha256,model,prompt_version,response_sha256,provider_http_status,request_key,run_id,owner_id FROM vision_v10_bailian_attempts WHERE trial_key=:trial"
                        ),
                        {"trial": TRIAL_KEY},
                    )
                    .mappings()
                    .one()
                )
                if (
                    previous["request_key"] != request_key
                    or previous["run_id"] != run_id
                    or previous["owner_id"] != owner_id
                ):
                    raise ContractError("trial_already_claimed")
                return {"sent": False, **safe_record(previous)}
        status: str = "unknown"
        error: str | None = "request_unknown"
        result: dict[str, Any] | None = None
        digest: str | None = None
        http_status: int | None = None
        try:
            response = client.send(request)
            http_status = response.status_code
            if response.status_code != 200:
                status, error = "provider_error", "provider_error"
            else:
                digest = hashlib.sha256(response.content).hexdigest()
                try:
                    result = validate_output(response.json())
                    status, error = "pending_review", None
                except (ContractError, ValueError):
                    status, error = "invalid_response", "invalid_response"
        except httpx.HTTPError:
            # The provider may have processed the request even when no response arrived.
            status, error = "unknown", "request_unknown"
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE vision_v10_bailian_attempts SET status=:status,error_code=:error,response_sha256=:digest,provider_http_status=:http_status,finished_at=now() WHERE trial_key=:trial AND request_key=:key AND status='inflight'"
                ),
                {
                    "status": status,
                    "error": error,
                    "digest": digest,
                    "http_status": http_status,
                    "trial": TRIAL_KEY,
                    "key": request_key,
                },
            )
    return {
        "sent": True,
        "status": status,
        "error_code": error,
        "catalog_sha256": BASE_CATALOG_SHA256,
        "model": config.model,
        "prompt_version": PROMPT_VERSION,
        "response_sha256": digest,
        "provider_http_status": http_status,
        "output": result,
        "review": "pending",
    }
