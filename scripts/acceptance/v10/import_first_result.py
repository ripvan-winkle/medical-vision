"""Copy the verified first response into the new A01 Run, without provider I/O."""

import hashlib
import json
import os
import stat
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api.v10_bailian_contract import validate_output
from medical_vision_api.v10_trial_contract import SCOPE_SHA256, case_data

ROOT = Path(__file__).resolve().parents[3]
FIRST = ROOT / "storage/v10-bailian-trial/first-response.json"
EXPECTED_FILE = "460a04e4fff006433fd29253149d4cb61847c663f46f8ac46007792327b3a3cd"
EXPECTED_RESPONSE = "87377a01fd01046c622e8a37d92a0782fad2c15b2356a9afde3101011ab4c7d2"
url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database, db.username) != (
    "127.0.0.1",
    15568,
    "vision_app",
    "vision_app",
):
    raise SystemExit("refusing non-isolated database")
fd = os.open(FIRST, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
try:
    info = os.fstat(fd)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or info.st_size > 16384
    ):
        raise SystemExit("invalid source permissions")
    with os.fdopen(fd, "rb", closefd=False) as source:
        raw = source.read()
finally:
    os.close(fd)
if hashlib.sha256(raw).hexdigest() != EXPECTED_FILE:
    raise SystemExit("first response file hash mismatch")
data = json.loads(raw)
result = data["result"]
if (
    data["operator_http_status"] != 200
    or result["status"] != "pending_review"
    or result["provider_http_status"] != 200
    or result["response_sha256"] != EXPECTED_RESPONSE
):
    raise SystemExit("first response metadata mismatch")
output = validate_output(
    {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps(result["output"], ensure_ascii=False)
                },
            }
        ]
    }
)
source = {
    "excerpt": "Failure of the lung to expand (inflate) completely.",
    "attribution": "National Cancer Institute, Dictionary of Cancer Terms: atelectasis",
    "url": "https://www.cancer.gov/publications/dictionaries/cancer-terms/def/atelectasis",
    "license": "NCI reuse policy",
    "license_url": "https://www.cancer.gov/policies/copyright-reuse",
    "location": "NCI Dictionary of Cancer Terms · atelectasis definition",
    "scope_version": "v10-bailian-synthetic-sources-20261118",
}
engine = create_engine(url)
with engine.begin() as conn:
    binding = (
        conn.execute(
            text(
                "SELECT b.run_id,b.owner_id,e.items,e.is_synthetic FROM vision_v10_trial_bindings b JOIN vision_research_runs r ON r.id=b.run_id AND r.owner_id=b.owner_id JOIN vision_research_evidence e ON e.run_id=r.id WHERE b.case_id='V10-A01'"
            )
        )
        .mappings()
        .one()
    )
    case_data("V10-A01", binding["items"], binding["is_synthetic"], allow_existing_a01=True)
    inserted = conn.execute(
        text(
            "INSERT INTO vision_v10_explanation_trials(case_id,run_id,owner_id,focus,knowledge_id,corpus_sha256,source_snapshot,result_origin,status,output_text,provider_http_status,response_sha256,finished_at) VALUES('V10-A01',:run,:owner,'E1','K1',:sha,CAST(:source AS jsonb),'real_first_import','pending_review',:output,200,:response,now()) ON CONFLICT DO NOTHING RETURNING case_id"
        ),
        {
            "run": binding["run_id"],
            "owner": binding["owner_id"],
            "sha": SCOPE_SHA256,
            "source": json.dumps(source, ensure_ascii=False),
            "output": output["text"],
            "response": EXPECTED_RESPONSE,
        },
    ).first()
    if not inserted:
        raise SystemExit("A01 already recorded; refusing overwrite")
engine.dispose()
print(
    "Verified A01 response mapped read-only into separate synthetic Run; no provider call"
)
