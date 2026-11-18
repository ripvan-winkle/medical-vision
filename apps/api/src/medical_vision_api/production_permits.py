"""Operator-granted single-attempt explanation permits; no secrets in ledger."""

import os
import re
import sys
import uuid
from typing import Any

from sqlalchemy import text

from .config import Settings
from .db import build_engine
from .research import evidence_fingerprint


class PersistentExternalPermit:
    def __init__(self, engine):
        self.engine = engine

    def consume(self, run_id: uuid.UUID | None, items: list[dict[str, Any]]) -> bool:
        if run_id is None:
            return False
        digest = evidence_fingerprint(items)
        with self.engine().begin() as conn:
            row = (
                conn.execute(
                    text(
                        "SELECT s.current_attempt_id,e.items FROM vision_research_stages s JOIN vision_research_evidence e ON e.run_id=s.run_id WHERE s.run_id=:run AND s.name='explanation' AND s.status='running' FOR UPDATE OF s"
                    ),
                    {"run": run_id},
                )
                .mappings()
                .first()
            )
            if (
                not row
                or not row["current_attempt_id"]
                or evidence_fingerprint(row["items"]) != digest
            ):
                return False
            attempt = row["current_attempt_id"]
            if conn.execute(
                text("SELECT 1 FROM vision_external_permits WHERE attempt_id=:attempt"),
                {"attempt": attempt},
            ).first():
                return False
            result = conn.execute(
                text(
                    "UPDATE vision_external_permits SET attempt_id=:attempt,consumed_at=now() WHERE id=(SELECT id FROM vision_external_permits WHERE run_id=:run AND evidence_sha256=:digest AND attempt_id IS NULL FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING id"
                ),
                {"run": run_id, "digest": digest, "attempt": attempt},
            ).first()
            return result is not None


def grant(engine, run_id: uuid.UUID, expected_digest: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
        raise ValueError("Invalid evidence digest")
    with engine.begin() as conn:
        items = conn.execute(
            text("SELECT items FROM vision_research_evidence WHERE run_id=:run"),
            {"run": run_id},
        ).scalar_one_or_none()
        if items is None or evidence_fingerprint(items) != expected_digest:
            raise ValueError("Evidence not found or digest changed")
        conn.execute(
            text(
                "INSERT INTO vision_external_permits(id,run_id,evidence_sha256) VALUES(:id,:run,:digest)"
            ),
            {"id": uuid.uuid4(), "run": run_id, "digest": expected_digest},
        )


def main() -> None:
    if (
        len(sys.argv) not in (3, 4)
        or sys.argv[1] not in ("fingerprint", "grant")
        or (sys.argv[1] == "fingerprint" and len(sys.argv) != 3)
        or (sys.argv[1] == "grant" and len(sys.argv) != 4)
    ):
        raise SystemExit(
            "Use: python -m medical_vision_api.production_permits fingerprint RUN_ID | grant RUN_ID EVIDENCE_SHA256"
        )
    if (
        os.environ.get("VISION_LOCAL_HTTP") != "0"
        or os.environ.get("VISION_TRUSTED_ORIGIN") != "https://vision.winklelabs.com"
        or not os.environ.get("VISION_DATABASE_PASSWORD_FILE")
        or os.environ.get("VISION_DATABASE_URL")
    ):
        raise SystemExit("Production secret-file configuration required")
    engine = build_engine(Settings.from_env())
    try:
        run_id = uuid.UUID(sys.argv[2])
        if sys.argv[1] == "fingerprint":
            with engine.connect() as conn:
                items = conn.execute(
                    text(
                        "SELECT items FROM vision_research_evidence WHERE run_id=:run"
                    ),
                    {"run": run_id},
                ).scalar_one_or_none()
                if items is None:
                    raise ValueError("Evidence not found")
                print(evidence_fingerprint(items))
        else:
            grant(engine, run_id, sys.argv[3])
            print("One external attempt authorized for the exact evidence")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
