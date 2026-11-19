"""Finite, explicit schema repair claims; never mutates a failed attempt."""

import json
import os
import re
import uuid
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import text

from .v19_grounded_contract import CASES, VERSION
from .v19_quality_registration import payload_digest

ERRORS = {
    "V19-N02": "invalid_response:unsent_or_undeclared_reference",
    "V19-N03": "invalid_response:invalid_response",
    "V19-N10": "invalid_response:answer_references_invalid",
}
PURPOSE = "targeted_schema_repair_once"


def registration(digest):
    try:
        path = Path(os.environ.get("VISION_V19_APPROVED_MANIFEST", ""))
        if (
            not path.is_absolute()
            or path.is_symlink()
            or path.stat().st_uid != os.getuid()
            or path.stat().st_mode & 0o077
        ):
            return None
        manifest = json.loads(path.read_text())
        if (
            set(manifest) != {"contract", "batch_id", "purpose", "requests"}
            or manifest["contract"] != VERSION
            or manifest["purpose"] != PURPOSE
        ):
            return None
        if str(uuid.UUID(manifest["batch_id"])) != manifest["batch_id"]:
            return None
        items = manifest["requests"]
        if not isinstance(items, list) or not 1 <= len(items) <= 3:
            return None
        found = None
        seen, sources = set(), set()
        for item in items:
            if set(item) != {
                "request_digest",
                "payload_digest",
                "source_snapshot_digest",
                "source_request_digest",
                "source_attempt_id",
                "owner_id",
                "run_id",
                "body_key",
                "case",
                "error_code",
                "max_deliveries",
            }:
                return None
            if (
                item["case"] not in ERRORS
                or item["error_code"] != ERRORS[item["case"]]
                or type(item["max_deliveries"]) is not int
                or item["max_deliveries"] != 1
            ):
                return None
            for key in (
                "request_digest",
                "payload_digest",
                "source_snapshot_digest",
                "source_request_digest",
            ):
                if not isinstance(item[key], str) or not re.fullmatch(
                    r"[0-9a-f]{64}", item[key]
                ):
                    return None
            for key in ("source_attempt_id", "owner_id", "run_id"):
                if str(uuid.UUID(item[key])) != item[key]:
                    return None
            if (
                not isinstance(item["body_key"], str)
                or not item["body_key"]
                or item["request_digest"] in seen
                or item["source_attempt_id"] in sources
            ):
                return None
            seen.add(item["request_digest"])
            sources.add(item["source_attempt_id"])
            if item["request_digest"] == digest:
                found = {k: v for k, v in manifest.items() if k != "requests"} | item
        return found
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def verify_source(
    conn, source_id, owner, run, key, question, original_payload, original_digest
):
    row = (
        conn.execute(
            text("SELECT * FROM vision_grounded_followups WHERE id=:id"),
            {"id": source_id},
        )
        .mappings()
        .first()
    )
    case = next((k for k in ERRORS if CASES[k]["question"] == question), None)
    if (
        not case
        or not row
        or row["status"] != "failed"
        or row["provider_http"] != 200
        or str(row["owner_id"]) != str(owner)
        or str(row["run_id"]) != str(run)
        or row["body_key"] != key
        or row["question"] != question
        or row["contract_version"] != VERSION
        or row["error_code"] != ERRORS[case]
        or row["request_digest"] != original_digest
        or row["source_snapshot"].get("payload") != original_payload
        or row["source_snapshot"].get("schema_repair")
    ):
        raise HTTPException(409, "结构修复来源与当前正文不匹配，不能发送")
    return {
        "source_attempt_id": str(source_id),
        "source_snapshot_digest": payload_digest(row["source_snapshot"]),
        "source_request_digest": row["request_digest"],
        "case": case,
        "error_code": row["error_code"],
        "max_deliveries": 1,
    }


def bound_registration(owner, run, key, digest, sources):
    permit = registration(digest)
    binding = sources.get("schema_repair_source")
    if not permit or not binding or any(permit.get(k) != v for k, v in binding.items()):
        return None
    if (
        permit["owner_id"] != str(owner)
        or permit["run_id"] != str(run)
        or permit["body_key"] != key
        or permit["payload_digest"] != payload_digest(sources["payload"])
    ):
        return None
    return permit


def lock_source(conn, permit):
    # A source lock serializes even different payloads and operation keys.
    row = (
        conn.execute(
            text(
                "SELECT status,source_snapshot,request_digest FROM vision_grounded_followups WHERE id=:id FOR UPDATE"
            ),
            {"id": uuid.UUID(permit["source_attempt_id"])},
        )
        .mappings()
        .first()
    )
    if (
        not row
        or row["status"] != "failed"
        or payload_digest(row["source_snapshot"]) != permit["source_snapshot_digest"]
        or row["request_digest"] != permit["source_request_digest"]
    ):
        raise HTTPException(409, "结构修复来源已变化")


def ensure_unused(conn, permit):
    existing = conn.execute(
        text(
            "SELECT id FROM vision_grounded_followups WHERE source_snapshot->'schema_repair'->>'source_attempt_id'=:source LIMIT 1"
        ),
        {"source": permit["source_attempt_id"]},
    ).first()
    if existing:
        raise HTTPException(409, "该失败交付已使用一次结构修复，不会重复发送")
