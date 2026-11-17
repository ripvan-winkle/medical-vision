"""Prove prepared real-trial DB remains unclaimed; all traffic blocked except TestClient."""

import json
import os
import tempfile
from pathlib import Path
from urllib.parse import quote

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from medical_vision_api.v10_bailian_operator import create_bailian_operator_app

ROOT = Path(__file__).resolve().parents[3]
state = ROOT / "storage/v10-bailian-trial"
secret = (state / "db.env").read_text().strip().split("=", 1)[1]
account = json.loads((state / "accounts.json").read_text())
url = f"postgresql+psycopg://vision_app:{quote(secret, safe='')}@127.0.0.1:15567/vision_app"
for name in (
    "VISION_DATABASE_PASSWORD_FILE",
    "VISION_V03_TEST_IMAGE_HASHES",
    "VISION_V03_TEST_FAIL_STAGE",
    "VISION_V03_INTEGRATION_URL",
    "VISION_REVIEW_REAL",
):
    os.environ.pop(name, None)
os.environ.update(
    {
        "VISION_DATABASE_URL": url,
        "VISION_LOCAL_HTTP": "1",
        "VISION_TRUSTED_ORIGIN": "http://127.0.0.1:15173",
        "VISION_IMAGE_ROOT": str((state / "images").resolve()),
        "VISION_SAMPLE_MANIFEST": "",
        "VISION_V10_BAILIAN_OPERATOR": "1",
        "VISION_V10_BAILIAN_BASE_URL": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "VISION_V10_BAILIAN_MODEL": "qwen3.8-flash",
    }
)
engine = create_engine(url)
with engine.connect() as conn:
    before = conn.execute(
        text("SELECT count(*) FROM vision_v10_bailian_attempts")
    ).scalar_one()
assert before == 0
original = httpx.Client.send


def no_outbound(self, request, *args, **kwargs):
    if request.url.host != "testserver":
        raise AssertionError("unexpected network request")
    return original(self, request, *args, **kwargs)


httpx.Client.send = no_outbound
try:
    with tempfile.TemporaryDirectory(prefix="v10-dummy-key-") as tmp:
        key = Path(tmp) / "dummy"
        key.write_text("offline-dummy")
        key.chmod(0o600)
        os.environ["VISION_V10_BAILIAN_KEY_FILE"] = str(key)
        with TestClient(
            create_bailian_operator_app(), headers={"Origin": "http://127.0.0.1:15173"}
        ) as client:
            assert (
                client.post(
                    "/api/auth/login",
                    json={
                        "username": account["username"],
                        "password": account["password"],
                    },
                ).status_code
                == 200
            )
            prefix = "/api/research-runs/" + account["run_id"]
            run = client.get(prefix)
            run.raise_for_status()
            assert run.json()["evidence"]["is_synthetic"] is True
            status = client.get(prefix + "/v10-bailian-attempt")
            status.raise_for_status()
            assert status.json()["status"] == "not_started"
            local = client.get(prefix + "/v10-local-explanation")
            local.raise_for_status()
            assert local.json()["source"] == "v10_local_stub"
finally:
    httpx.Client.send = original
with engine.connect() as conn:
    after = conn.execute(
        text("SELECT count(*) FROM vision_v10_bailian_attempts")
    ).scalar_one()
assert after == before == 0
result = {
    "trial_db": "127.0.0.1:15567/vision_app",
    "synthetic_evidence": True,
    "status": "not_started",
    "attempt_rows_before": before,
    "attempt_rows_after": after,
    "provider_calls": 0,
    "outbound_guard": "all non-TestClient HTTP blocked",
}
(ROOT / "docs/acceptance/v0.10/bailian-trial-readonly.json").write_text(
    json.dumps(result, indent=2) + "\n"
)
print(json.dumps(result))
engine.dispose()
