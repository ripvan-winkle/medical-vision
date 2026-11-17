"""Local Lead review: inspect, then publish an exact hashed knowledge snapshot."""

import argparse
import hashlib
import json
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

parser = argparse.ArgumentParser()
parser.add_argument("action", choices=("show", "approve"))
parser.add_argument("case", choices=("V10-A04", "V10-A07", "V10-A10", "V10-A13"))
parser.add_argument("--sha256")
parser.add_argument("--note")
args = parser.parse_args()
url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database, db.username) != (
    "127.0.0.1",
    15570,
    "vision_app",
    "vision_app",
):
    raise SystemExit("refusing non-v2 database")
engine = create_engine(url)
with engine.begin() as conn:
    row = (
        conn.execute(
            text(
                "SELECT * FROM vision_v10_knowledge_attempts_v2 WHERE case_id=:case FOR UPDATE"
            ),
            {"case": args.case},
        )
        .mappings()
        .one()
    )
    if row["status"] != "pending_review" or not row["knowledge_text"]:
        raise SystemExit("no structurally valid review candidate")
    digest = hashlib.sha256(row["knowledge_text"].encode()).hexdigest()
    if args.action == "show":
        print(
            json.dumps(
                {
                    "case": args.case,
                    "knowledge_text": row["knowledge_text"],
                    "knowledge_sha256": digest,
                    "source_snapshot": row["source_snapshot"],
                    "response_sha256": row["response_sha256"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if (
            os.environ.get("VISION_V10_LEAD_APPROVAL") != "YES"
            or args.sha256 != digest
            or not args.note
            or len(args.note.strip()) < 12
        ):
            raise SystemExit(
                "explicit Lead approval, matching digest and review note required"
            )
        inserted = conn.execute(
            text(
                "INSERT INTO vision_v10_knowledge_approved_v2(case_id,run_id,owner_id,focus,knowledge_id,scope_sha256,source_snapshot,knowledge_text,knowledge_sha256,result_origin,review_note) VALUES(:case,:run,:owner,:focus,:knowledge,:scope,CAST(:source AS jsonb),:body,:sha,'trial_provider',:note) ON CONFLICT DO NOTHING RETURNING case_id"
            ),
            {
                "case": args.case,
                "run": row["run_id"],
                "owner": row["owner_id"],
                "focus": row["focus"],
                "knowledge": row["knowledge_id"],
                "scope": row["scope_sha256"],
                "source": json.dumps(row["source_snapshot"], ensure_ascii=False),
                "body": row["knowledge_text"],
                "sha": digest,
                "note": args.note.strip(),
            },
        ).first()
        if not inserted:
            raise SystemExit("approved snapshot already exists; refusing overwrite")
        print("Lead-reviewed knowledge snapshot published")
engine.dispose()
