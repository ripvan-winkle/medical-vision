"""Explicit v4 quality batch registration stored with existing ordinary claims."""

import hashlib
import json
import os
import re
import uuid
from pathlib import Path

CONTRACT = "vision-v19-grounded-followup-v4"
PURPOSES = {
    "V19-N01": "minimal_evidence_routing_correction",
    **{f"V19-N{i:02d}": "first_v4_semantic_evaluation" for i in range(2, 11)},
}


SOURCE_CLARIFICATION_MODE = "source_clarification_ordinary_reuse"
SOURCE_CLARIFICATION_PURPOSE = "ordinary_cross_time_n01_n02_reuse"
# Exact independently reviewed private N02 artifact lineage. These hashes are
# evidence bindings, not approval of a future response or permission by themselves.
SOURCE_CLARIFICATION_PROOF = {
    "private_request_digest": "df8a9c6462126947aea64d782aeb9b5d73d0109db015f02b5020061374bb26f0",
    "private_envelope_digest": "355e23cfc6e40e056fc02e6f7f906d7ae5d782d883e1927f3cf0c6da68eee333",
    "private_projection_digest": "a465c0ac09ffb7efaf88a5ebcdd1a532fefb58b422b2c2c969f547cb0330e461",
}


def source_clarification_registration(manifest, digest):
    if (
        set(manifest) != {"contract", "mode", "batch_id", "requests"}
        or manifest["contract"] != CONTRACT
        or manifest["mode"] != SOURCE_CLARIFICATION_MODE
    ):
        return None
    if str(uuid.UUID(manifest["batch_id"])) != manifest["batch_id"]:
        return None
    requests = manifest["requests"]
    if (
        not isinstance(requests, list)
        or len(requests) != 1
        or not isinstance(requests[0], dict)
    ):
        return None
    item = requests[0]
    if set(item) != {
        "request_digest",
        "payload_digest",
        "owner_id",
        "run_id",
        "body_key",
        "case",
        "purpose",
        "source_n01_attempt_id",
        "source_n01_response_digest",
        *SOURCE_CLARIFICATION_PROOF,
    }:
        return None
    if item["case"] != "V19-N02" or item["purpose"] != SOURCE_CLARIFICATION_PURPOSE:
        return None
    if any(item[key] != value for key, value in SOURCE_CLARIFICATION_PROOF.items()):
        return None
    if item["request_digest"] != digest or digest != item["private_request_digest"]:
        return None
    for key in ("payload_digest", "source_n01_response_digest"):
        if not isinstance(item[key], str) or not re.fullmatch(
            r"[0-9a-f]{64}", item[key]
        ):
            return None
    for key in ("owner_id", "run_id", "source_n01_attempt_id"):
        if str(uuid.UUID(item[key])) != item[key]:
            return None
    if not isinstance(item["body_key"], str) or not item["body_key"]:
        return None
    return {k: v for k, v in manifest.items() if k != "requests"} | item


def registration(digest):
    try:
        p = Path(os.environ.get("VISION_V19_APPROVED_MANIFEST", ""))
        if (
            not p.is_absolute()
            or p.is_symlink()
            or p.stat().st_uid != os.getuid()
            or p.stat().st_mode & 0o077
        ):
            return None
        m = json.loads(p.read_text())
        if isinstance(m, dict) and m.get("mode") == SOURCE_CLARIFICATION_MODE:
            return source_clarification_registration(m, digest)
        if (
            set(m)
            != {
                "contract",
                "batch_id",
                "source_rejected_delivery_id",
                "source_response_digest",
                "requests",
                "source_v2_attempt_id",
                "source_v2_response_digest",
                "source_v3_attempt_id",
                "source_v3_response_digest",
            }
            or m["contract"] != CONTRACT
        ):
            return None
        for k in (
            "batch_id",
            "source_rejected_delivery_id",
            "source_v2_attempt_id",
            "source_v3_attempt_id",
        ):
            if str(uuid.UUID(m[k])) != m[k]:
                return None
        if not re.fullmatch(
            "[0-9a-f]{64}", m["source_response_digest"]
        ) or not re.fullmatch("[0-9a-f]{64}", m["source_v2_response_digest"]):
            return None
        if not re.fullmatch("[0-9a-f]{64}", m["source_v3_response_digest"]):
            return None
        if not isinstance(m["requests"], list) or len(m["requests"]) > 10:
            return None
        seen = set()
        selected = None
        for item in m["requests"]:
            if set(item) != {
                "request_digest",
                "owner_id",
                "run_id",
                "body_key",
                "case",
                "purpose",
                "payload_digest",
            }:
                return None
            if (
                item["case"] not in PURPOSES
                or item["purpose"] != PURPOSES[item["case"]]
            ):
                return None
            if item["request_digest"] in seen:
                return None
            seen.add(item["request_digest"])
            for k in ("request_digest", "payload_digest"):
                if not re.fullmatch("[0-9a-f]{64}", item[k]):
                    return None
            for k in ("owner_id", "run_id"):
                if str(uuid.UUID(item[k])) != item[k]:
                    return None
            if not isinstance(item["body_key"], str) or not item["body_key"]:
                return None
            if item["request_digest"] == digest:
                selected = item
        if not selected:
            return None
        return {k: v for k, v in m.items() if k != "requests"} | selected
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def payload_digest(payload):
    return hashlib.sha256(
        json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
