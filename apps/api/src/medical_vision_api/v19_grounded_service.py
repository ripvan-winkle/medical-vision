"""Explicit text-only trial adapter; no calls on import, read, or retry."""

import hashlib
import json
import logging
import os
import re
import shlex
import socket
from pathlib import Path

import httpx

from .explainer import ExplainerError, validate_url
from .v19_grounded_contract import (
    ContractError,
    build_body,
    case_for_question,
    validate_output,
    verify_body,
)
from .v19_private_diagnostics import capture, retain_grounded_response
from .v27_answer_guidance import CASE_GUIDANCE


class GroundedError(Exception):
    def __init__(self, code, status=None, diagnostic=None, private_evidence=None):
        self.private_evidence = private_evidence
        self.code, self.status, self.diagnostic = code, status, diagnostic
        super().__init__(code)


def transport_diagnostic(exc):
    # Exception messages can contain URLs/credentials. Store allowlisted labels only.
    cause = exc
    for _ in range(8):
        if isinstance(cause, socket.gaierror):
            return "dns:gaierror"
        cause = cause.__cause__ or cause.__context__
        if cause is None:
            break
    for cls, phase in (
        (httpx.ConnectTimeout, "connect"),
        (httpx.ConnectError, "connect"),
        (httpx.WriteTimeout, "write"),
        (httpx.WriteError, "write"),
        (httpx.ReadTimeout, "read"),
        (httpx.ReadError, "read"),
        (httpx.PoolTimeout, "pool"),
        (httpx.RemoteProtocolError, "read"),
    ):
        if isinstance(exc, cls):
            return phase + ":" + cls.__name__
    return "transport:TransportError"


def log_request_id(headers):
    value = headers.get("x-request-id") or headers.get("request-id")
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        logging.getLogger(__name__).warning(
            "v19 provider_request_id_sha256=%s",
            hashlib.sha256(value.encode()).hexdigest(),
        )


def private_json(path):
    p = Path(path)
    if (
        not p.is_absolute()
        or p.is_symlink()
        or p.stat().st_uid != os.getuid()
        or p.stat().st_mode & 0o077
    ):
        raise ValueError("private file required")
    return json.loads(p.read_text())


def encoded(payload, *, v27=False):
    raw = json.dumps(
        build_body(payload, v27=v27), ensure_ascii=False, separators=(",", ":")
    ).encode()
    verify_body(raw, payload, v27=v27)
    return raw


def request_digest(payload, *, v27=False):
    return hashlib.sha256(encoded(payload, v27=v27)).hexdigest()


def authorized_digest(value):
    from .v19_quality_registration import registration
    from .v19_schema_repair import registration as repair_registration

    return os.environ.get("VISION_V19_ENABLE_REAL") == "1" and (
        registration(value) is not None or repair_registration(value) is not None
    )


def authorized_recovery(digest, binding):
    if os.environ.get("VISION_V19_ENABLE_REAL") != "1" or not isinstance(binding, dict):
        return False
    try:
        manifest = private_json(os.environ.get("VISION_V19_RECOVERY_MANIFEST", ""))
        expected = {
            "contract": "vision-v19-one-time-recovery-v1",
            "request_digest": digest,
            **binding,
        }
        return (
            set(binding)
            == {
                "permit_id",
                "batch_id",
                "supersedes_attempt_id",
                "source_snapshot_digest",
            }
            and manifest == expected
        )
    except (OSError, ValueError, TypeError):
        return False


def authorized_diagnostic_retest(digest, binding):
    if os.environ.get("VISION_V19_ENABLE_REAL") != "1" or not isinstance(binding, dict):
        return False
    try:
        if set(binding) != {
            "permit_id",
            "batch_id",
            "source_completed_delivery_id",
            "source_snapshot_digest",
        }:
            return False
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            return False
        import uuid

        for key in ("permit_id", "batch_id", "source_completed_delivery_id"):
            if str(uuid.UUID(binding[key])) != binding[key]:
                return False
        if not re.fullmatch(r"[0-9a-f]{64}", binding["source_snapshot_digest"]):
            return False
        return private_json(os.environ.get("VISION_V19_DIAGNOSTIC_MANIFEST", "")) == {
            "contract": "vision-v19-completed-failed-retest-v1",
            "request_digest": digest,
            **binding,
        }
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def configuration():
    path = Path(os.environ.get("VISION_V19_CONFIG_FILE", ""))
    if (
        not path.is_absolute()
        or path.is_symlink()
        or path.stat().st_uid != os.getuid()
        or path.stat().st_mode & 0o077
    ):
        raise GroundedError("not_configured")
    values = {}
    for line in path.read_text().splitlines():
        line = line.removeprefix("export ").strip()
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            parts = shlex.split(value)
            if len(parts) == 1:
                values[key] = parts[0]
    endpoint = validate_url(values.get("VISION_EXPLAINER_BASE_URL", ""))
    if values.get("VISION_EXPLAINER_MODEL") != "qwen3.8-flash" or not values.get(
        "VISION_EXPLAINER_API_KEY"
    ):
        raise GroundedError("not_configured")
    return endpoint, values["VISION_EXPLAINER_API_KEY"]


def send(payload, *, transport=None, recovery=None, diagnostic_retest=None, v27_binding=None):
    v27 = v27_binding is not None
    raw = encoded(payload, v27=True) if v27 else encoded(payload)
    digest = hashlib.sha256(raw).hexdigest()
    if sum(binding is not None for binding in (recovery, diagnostic_retest, v27_binding)) > 1:
        raise GroundedError("not_authorized")
    if v27_binding is not None:
        from .v27_batch import permitted

        authorized = permitted(v27_binding, payload, digest)
    elif diagnostic_retest is not None:
        authorized = authorized_diagnostic_retest(digest, diagnostic_retest)
    elif recovery is not None:
        authorized = authorized_recovery(digest, recovery)
    else:
        authorized = authorized_digest(digest)
    if not authorized:
        raise GroundedError("not_authorized")
    try:
        endpoint, key = configuration()
        with httpx.Client(
            transport=transport, timeout=30, follow_redirects=False, trust_env=False
        ) as client:
            response = client.post(
                endpoint,
                content=raw,
                headers={
                    "Authorization": "Bearer " + key,
                    "Content-Type": "application/json",
                },
            )
    except httpx.TransportError as exc:
        diagnostic = transport_diagnostic(exc)
        logging.getLogger(__name__).warning("v19 transport_failure=%s", diagnostic)
        raise GroundedError("unknown", diagnostic=diagnostic) from None
    except (OSError, ValueError, ExplainerError):
        raise GroundedError("not_configured") from None
    log_request_id(response.headers)
    if response.status_code != 200:
        raise GroundedError("provider_error", response.status_code)
    guided = v27 and case_for_question(payload["question"]) in CASE_GUIDANCE
    if "source_clarification" in payload or guided:
        evidence = retain_grounded_response(response.content, payload, api_key=key, v27=guided)
        if evidence["status"] != "safe_pending_independent_review":
            raise GroundedError(
                "invalid_response", response.status_code, evidence["reason"], evidence
            ) from None
        actual = evidence["response"]
        return (
            {
                "text": actual["answer"],
                "references": actual["references"],
                "next_step": actual["next_step"],
            },
            response.status_code,
            evidence,
        )
    try:
        envelope = response.json()
    except ValueError:
        evidence = capture(response.content, "response_json_invalid", api_key=key)
        raise GroundedError(
            "invalid_response", response.status_code, "response_json_invalid", evidence
        ) from None
    try:
        return validate_output(envelope, payload), response.status_code
    except (ValueError, KeyError, TypeError) as exc:
        code = str(exc) if isinstance(exc, ContractError) else "invalid_response"
        evidence = capture(response.content, code, api_key=key)
        raise GroundedError(
            "invalid_response",
            response.status_code,
            evidence["validation_code"],
            evidence,
        ) from None
