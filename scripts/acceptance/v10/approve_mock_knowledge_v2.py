"""Test-only approval; hard restricted to the isolated mock browser database."""

import hashlib
import json
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database, db.username) != (
    "127.0.0.1",
    15571,
    "vision_app",
    "vision_app",
):
    raise SystemExit("mock browser database required")
engine = create_engine(url)
with engine.begin() as conn:
    row = (
        conn.execute(
            text(
                "SELECT * FROM vision_v10_knowledge_attempts_v2 WHERE case_id='V10-A13' AND status='pending_review'"
            )
        )
        .mappings()
        .one()
    )
    body = row["knowledge_text"]
    if body != "肿块可为良性或恶性。":
        raise SystemExit("not the expected mock text")
    conn.execute(
        text(
            "INSERT INTO vision_v10_knowledge_approved_v2(case_id,run_id,owner_id,focus,knowledge_id,scope_sha256,source_snapshot,knowledge_text,knowledge_sha256,result_origin,review_note) VALUES(:case,:run,:owner,:focus,:knowledge,:scope,CAST(:source AS jsonb),:body,:sha,'synthetic_mock','synthetic mock review only')"
        ),
        {
            "case": row["case_id"],
            "run": row["run_id"],
            "owner": row["owner_id"],
            "focus": row["focus"],
            "knowledge": row["knowledge_id"],
            "scope": row["scope_sha256"],
            "source": json.dumps(row["source_snapshot"]),
            "body": body,
            "sha": hashlib.sha256(body.encode()).hexdigest(),
        },
    )
engine.dispose()
print("Mock-only review snapshot created")
