"""Read-only A01 approval and A13 state checks in the isolated v2 DB."""

import json
import os
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api.config import Settings
from medical_vision_api.main import create_app

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / "storage/v10-knowledge-v2"
url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database, db.username) != (
    "127.0.0.1",
    15570,
    "vision_app",
    "vision_app",
):
    raise SystemExit("wrong v2 DB")
accounts = json.loads((STATE / "accounts.json").read_text())
engine = create_engine(url)
with engine.connect() as conn:
    attempts_before = conn.execute(
        text("SELECT count(*) FROM vision_v10_knowledge_attempts_v2")
    ).scalar_one()
    approvals = conn.execute(
        text("SELECT case_id,result_origin FROM vision_v10_knowledge_approved_v2")
    ).all()
assert ("V10-A01", "real_first_import") in approvals
os.environ.update(
    {
        "VISION_LOCAL_HTTP": "1",
        "VISION_TRUSTED_ORIGIN": "http://127.0.0.1:15173",
        "VISION_IMAGE_ROOT": str(STATE / "images"),
    }
)
original = httpx.Client.send


def only_test(self, request, **kwargs):
    if request.url.host != "testserver":
        raise RuntimeError("external HTTP forbidden")
    return original(self, request, **kwargs)


httpx.Client.send = only_test
with TestClient(
    create_app(Settings(url), run_check_worker=False),
    headers={"Origin": "http://127.0.0.1:15173"},
) as client:
    a = accounts["V10-A01"]
    assert (
        client.post(
            "/api/auth/login",
            json={"username": a["username"], "password": a["password"]},
        ).status_code
        == 200
    )
    path = f"/api/research-runs/{a['run_id']}/v10-trial-explanations"
    result = client.get(path).json()
    assert result["can_submit"] is False
    item = result["items"][0]
    assert item["status"] == "approved" and item["result_origin"] == "real_first_import"
    assert item["output_text"] == "通用知识定义肺不张为肺部未能完全扩张（充气）。"
    assert "分数" not in item["output_text"] and item["focus"] == "E1"
    assert client.post(path, json={}).status_code == 405
    assert client.post("/api/auth/logout").status_code == 200
    a = accounts["V10-A13"]
    assert (
        client.post(
            "/api/auth/login",
            json={"username": a["username"], "password": a["password"]},
        ).status_code
        == 200
    )
    path = f"/api/research-runs/{a['run_id']}/v10-trial-explanations"
    items = client.get(path).json()["items"]
    assert not items or (
        items[0]["focus"] == "E5"
        and items[0]["status"]
        in {
            "inflight",
            "pending_review",
            "approved",
            "unknown",
            "invalid_response",
            "provider_error",
        }
    )
    assert client.post(path, json={}).status_code == 405
with engine.connect() as conn:
    assert (
        conn.execute(
            text("SELECT count(*) FROM vision_v10_knowledge_attempts_v2")
        ).scalar_one()
        == attempts_before
    )
engine.dispose()
print("A01 approved knowledge-only mapping and A13 state verified; no network")
