"""Read-only check of first-response mapping in the dedicated trial DB."""

import json
import os
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api.config import Settings
from medical_vision_api.main import create_app
from medical_vision_api.v10_trial_contract import case_data

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / "storage/v10-synthetic-five"
url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database) != ("127.0.0.1", 15568, "vision_app"):
    raise SystemExit("wrong database")
accounts = json.loads((STATE / "accounts.json").read_text())
engine = create_engine(url)
with engine.connect() as conn:
    bindings = (
        conn.execute(
            text(
                "SELECT b.case_id,e.items,e.is_synthetic FROM vision_v10_trial_bindings b JOIN vision_research_evidence e ON e.run_id=b.run_id ORDER BY b.case_id"
            )
        )
        .mappings()
        .all()
    )
    before = conn.execute(
        text(
            "SELECT case_id,result_origin,status FROM vision_v10_explanation_trials ORDER BY case_id"
        )
    ).all()
assert len(bindings) == 5
for row in bindings:
    case_data(
        row["case_id"], row["items"], row["is_synthetic"], allow_existing_a01=True
    )
assert before == [("V10-A01", "real_first_import", "pending_review")]
os.environ.update(
    {
        "VISION_LOCAL_HTTP": "1",
        "VISION_TRUSTED_ORIGIN": "http://127.0.0.1:15173",
        "VISION_IMAGE_ROOT": str(STATE / "images"),
    }
)
original = httpx.Client.send


def only_testclient(self, request, **kwargs):
    if request.url.host != "testserver":
        raise RuntimeError("external HTTP forbidden")
    return original(self, request, **kwargs)


httpx.Client.send = only_testclient
with TestClient(
    create_app(Settings(url), run_check_worker=False),
    headers={"Origin": "http://127.0.0.1:15173"},
) as client:
    account = accounts["V10-A01"]
    path = f"/api/research-runs/{account['run_id']}/v10-trial-explanations"
    assert client.get(path).status_code == 401
    assert (
        client.post(
            "/api/auth/login",
            json={"username": account["username"], "password": account["password"]},
        ).status_code
        == 200
    )
    result = client.get(path).json()
    assert result["can_submit"] is False
    item = result["items"][0]
    assert (
        item["focus"] == "E1"
        and item["knowledge_id"] == "K1"
        and item["result_origin"] == "real_first_import"
    )
    assert (
        item["source_snapshot"]["excerpt"]
        == "Failure of the lung to expand (inflate) completely."
    )
    assert client.post(path, json={}).status_code == 405
with engine.connect() as conn:
    after = conn.execute(
        text(
            "SELECT case_id,result_origin,status FROM vision_v10_explanation_trials ORDER BY case_id"
        )
    ).all()
assert before == after
engine.dispose()
print(
    "Five synthetic bindings and first import read-only checks passed; no provider calls"
)
