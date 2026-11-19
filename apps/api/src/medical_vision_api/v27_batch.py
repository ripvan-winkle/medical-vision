"""Exact local batch permissions and audit records for frozen grounded questions."""

import argparse
import hashlib
import json
import os
import re
import stat
import uuid
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url

from .config import Settings
from .db import build_engine
from .v19_grounded_contract import CASES, VERSION, digest

CONTRACT = "vision-v27-local-followup-batch-v1"
FIRST, SECOND = "V19-N01", "V19-N02"
LOCAL_ORIGIN = "http://127.0.0.1:15173"


def valid_uuid(value):
    return isinstance(value, str) and str(uuid.UUID(value)) == value


def configured_batch():
    if (
        os.environ.get("VISION_V27_ENABLE_BATCH") != "1"
        or os.environ.get("VISION_LOCAL_HTTP") != "1"
        or os.environ.get("VISION_TRUSTED_ORIGIN") != LOCAL_ORIGIN
        or not Path(os.environ.get("VISION_V27_BATCH_MANIFEST", "")).is_absolute()
    ):
        return None
    value = os.environ.get("VISION_V27_BATCH_ID")
    try:
        if (
            valid_uuid(value)
            and make_url(Settings.from_env().database_url).host == "127.0.0.1"
        ):
            return value
    except ValueError:
        pass
    return None


def approval_rows(batch_id):
    if not batch_id or configured_batch() != batch_id:
        return {}
    try:
        fd = os.open(
            os.environ["VISION_V27_BATCH_MANIFEST"],
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
        )
        with os.fdopen(fd, "rb") as file:
            info = os.fstat(file.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077
            ):
                return {}
            raw = file.read(65537)
            if len(raw) > 65536:
                return {}
        manifest = json.loads(raw, object_pairs_hook=unique_fields)
        if set(manifest) != {"contract", "batch_id", "requests"} or (
            manifest["contract"] != CONTRACT or manifest["batch_id"] != batch_id
        ):
            return {}
        requests = manifest["requests"]
        if not isinstance(requests, list) or len(requests) > len(CASES):
            return {}
        rows = {}
        request_digests = set()
        for row in requests:
            case = row["case"]
            fields = {
                "case",
                "owner_id",
                "run_id",
                "body_key",
                "request_digest",
                "payload_digest",
            }
            if case == SECOND:
                fields |= {"first_attempt_id", "first_response_digest"}
            if (
                set(row) != fields
                or case not in CASES
                or case in rows
                or row["request_digest"] in request_digests
            ):
                return {}
            if not all(valid_uuid(row[name]) for name in ("owner_id", "run_id")):
                return {}
            if not re.fullmatch(r"machine:[0-9a-f]{64}", row["body_key"]):
                return {}
            if not all(
                re.fullmatch(r"[0-9a-f]{64}", row[name])
                for name in ("request_digest", "payload_digest")
            ):
                return {}
            if case == SECOND and (
                not valid_uuid(row["first_attempt_id"])
                or not re.fullmatch(r"[0-9a-f]{64}", row["first_response_digest"])
            ):
                return {}
            rows[case] = row
            request_digests.add(row["request_digest"])
        return rows
    except (OSError, KeyError, ValueError, TypeError):
        return {}


def unique_fields(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("duplicate manifest field")
    return value


def permitted(binding, payload, request_digest):
    if not isinstance(binding, dict):
        return False
    batch_id = binding.get("batch_id")
    row = approval_rows(batch_id).get(binding.get("case"))
    return bool(row) and (
        binding == {"batch_id": batch_id, **row}
        and request_digest == row["request_digest"]
        and digest(payload) == row["payload_digest"]
        and payload.get("question") == CASES[row["case"]]["question"]
    )


def claim_digest(binding):
    key = f"{CONTRACT}:{binding['batch_id']}:{binding['case']}:{binding['request_digest']}"
    return hashlib.sha256(key.encode()).hexdigest()


def wire_held(conn, request_digest):
    return conn.execute(
        text("""
        SELECT EXISTS (
          SELECT 1 FROM vision_grounded_followups
            WHERE (request_digest=:digest OR source_snapshot->'v27_batch'->>'request_digest'=:digest)
              AND status IN ('inflight','unknown','pending_review')
          UNION ALL
          SELECT 1 FROM vision_grounded_recovery_deliveries
            WHERE request_digest=:digest AND status IN ('inflight','unknown','pending_review')
          UNION ALL
          SELECT 1 FROM vision_grounded_diagnostic_deliveries
            WHERE request_digest=:digest AND status IN ('inflight','unknown','pending_review')
        )
    """),
        {"digest": request_digest},
    ).scalar_one()


def claimed(conn, batch_id, case):
    return (
        conn.execute(
            text("""
        SELECT * FROM vision_grounded_followups
        WHERE source_snapshot->'v27_batch'->>'batch_id'=:batch
          AND source_snapshot->'v27_batch'->>'case'=:case
    """),
            {"batch": batch_id, "case": case},
        )
        .mappings()
        .one_or_none()
    )


def approved_first(conn, batch_id, owner, run, body_key):
    row = claimed(conn, batch_id, FIRST)
    if (
        row is None
        or row["status"] != "approved"
        or not row["reviewed_at"]
        or not row["review_note"]
        or row["provider_http"] != 200
        or row["owner_id"] != owner
        or row["run_id"] != run
        or row["contract_version"] != VERSION
        or row["body_key"] != body_key
        or row["question"] != CASES[FIRST]["question"]
        or not isinstance(row["response"], dict)
        or digest(row["response"]) != row["response_digest"]
    ):
        return None
    return row


def review(conn, batch_id, attempt, response_digest, decision, note):
    if decision not in {"approved", "rejected"} or not note.strip():
        raise ValueError("review decision and note required")
    row = review_row(conn, batch_id, attempt, lock=True)
    if (
        row["status"] != "pending_review"
        or row["provider_http"] != 200
        or response_digest != row["response_digest"]
        or digest(row["response"]) != response_digest
    ):
        raise ValueError("pending response or digest does not match this batch")
    conn.execute(
        text("""
        UPDATE vision_grounded_followups SET status=:decision, reviewed_at=now(), review_note=:note
        WHERE id=:id
    """),
        {"id": attempt, "decision": decision, "note": note.strip()},
    )


def review_row(conn, batch_id, attempt, *, lock=False):
    query = """SELECT * FROM vision_grounded_followups
               WHERE id=:id AND source_snapshot->'v27_batch'->>'batch_id'=:batch"""
    row = (
        conn.execute(
            text(query + (" FOR UPDATE" if lock else "")),
            {
                "id": attempt,
                "batch": batch_id,
            },
        )
        .mappings()
        .one_or_none()
    )
    if row is None or row["contract_version"] != VERSION:
        raise ValueError("attempt does not belong to this batch")
    return row


def main():
    parser = argparse.ArgumentParser(
        description="Review a v0.27 response on the local operator console"
    )
    parser.add_argument("action", choices=("show", "approve", "reject"))
    parser.add_argument("attempt", type=uuid.UUID)
    parser.add_argument("--sha256")
    parser.add_argument("--note")
    args = parser.parse_args()
    batch_id = configured_batch()
    if not batch_id or os.environ.get("VISION_V27_LEAD_REVIEW") != "YES":
        parser.error(
            "an explicit local batch and Lead review authorization are required"
        )
    if args.action != "show" and (not args.note or not args.sha256):
        parser.error("a response SHA-256 and review note are required")
    engine = build_engine(Settings.from_env())
    try:
        with engine.begin() as conn:
            if args.action == "show":
                row = review_row(conn, batch_id, args.attempt)
                print(
                    json.dumps(
                        {
                            "status": row["status"],
                            "question": row["question"],
                            "response": row["response"],
                            "response_digest": row["response_digest"],
                            "request_digest": row["source_snapshot"]["v27_batch"][
                                "request_digest"
                            ],
                            "payload": row["source_snapshot"]["payload"],
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
            else:
                decision = "approved" if args.action == "approve" else "rejected"
                review(conn, batch_id, args.attempt, args.sha256, decision, args.note)
    except ValueError as exc:
        parser.error(str(exc))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
