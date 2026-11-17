"""Lead-only local, read-only inspection of preserved legacy attempts."""

import argparse
import json
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

parser = argparse.ArgumentParser()
parser.add_argument(
    "case", choices=("V10-A01", "V10-A04", "V10-A07", "V10-A10", "V10-A13")
)
args = parser.parse_args()
if os.environ.get("VISION_V10_LEAD_REVIEW") != "YES":
    raise SystemExit("explicit Lead review mode required")
url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database, db.username) != (
    "127.0.0.1",
    15568,
    "vision_app",
    "vision_app",
):
    raise SystemExit("legacy database required")
engine = create_engine(url)
with engine.begin() as conn:
    conn.execute(text("SET TRANSACTION READ ONLY"))
    row = (
        conn.execute(
            text(
                "SELECT case_id,focus,knowledge_id,source_snapshot,status,output_text,provider_http_status,response_sha256 FROM vision_v10_explanation_trials WHERE case_id=:case"
            ),
            {"case": args.case},
        )
        .mappings()
        .first()
    )
    print(
        json.dumps(
            dict(row) if row else {"status": "no_legacy_attempt"},
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )
engine.dispose()
