"""Read a v16 synthetic report using the original code in a child interpreter."""

import json
import os
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from medical_vision_api.config import Settings
from medical_vision_api.main import create_app

env = os.environ["VISION_LEGACY_DATABASE_URL"]
parsed = make_url(env)
assert (
    parsed.host == "127.0.0.1"
    and parsed.port == 15641
    and parsed.database.startswith("vision_v17_legacy_")
)
account = json.loads(
    (Path(os.environ["VISION_V16_FIXTURE_DIR"]) / "accounts.json").read_text()
)["a"]
original = httpx.Client.send


def local(client, request, **kwargs):
    assert request.url.host == "testserver"
    return original(client, request, **kwargs)


httpx.Client.send = local
result = {}
with TestClient(
    create_app(Settings(env), run_check_worker=False),
    headers={"Origin": "http://127.0.0.1:15173"},
) as client:
    assert (
        client.post(
            "/api/auth/login", json={k: account[k] for k in ("username", "password")}
        ).status_code
        == 200
    )
    for run, revisions in [
        (account["runs"][0], account["revisions"]),
        (account["second_run"], account["second_revisions"]),
    ]:
        for revision in revisions:
            attempts = f"/api/research-runs/{run}/revisions/{revision}/report/attempts"
            found = client.get(attempts).json()["items"]
            for item in found:
                path = f"{attempts}/{item['id']}/snapshot"
                response = client.get(path)
                assert response.status_code == 200
                result[path] = response.json()
print(json.dumps(result, ensure_ascii=False))
