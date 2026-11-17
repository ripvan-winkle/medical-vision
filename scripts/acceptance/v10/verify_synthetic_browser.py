"""Read/permission checks against the no-network browser mock station."""

import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[3]
accounts = json.loads(
    (ROOT / "storage/v10-synthetic-browser/accounts.json").read_text()
)
origin = {"Origin": "http://127.0.0.1:15234"}
base = "http://127.0.0.1:15234"
with httpx.Client(base_url=base, headers=origin, timeout=10, trust_env=False) as client:
    own, other, first = (accounts[x] for x in ("V10-A04", "V10-A07", "V10-A01"))
    path = f"/api/research-runs/{own['run_id']}/v10-trial-explanations"
    assert client.get(path).status_code == 401
    assert (
        client.post(
            "/api/auth/login",
            json={"username": other["username"], "password": other["password"]},
        ).status_code
        == 200
    )
    assert client.get(path).status_code == 404
    assert client.post(path, json={}).status_code == 404
    assert client.post("/api/auth/logout").status_code == 200
    assert (
        client.post(
            "/api/auth/login",
            json={"username": own["username"], "password": own["password"]},
        ).status_code
        == 200
    )
    response = client.get(path)
    assert response.status_code == 200
    before = response.json()
    assert before["items"][0]["result_origin"] == "synthetic_mock"
    assert client.get(path).json() == before
    assert client.post(path, json={"custom": "rejected"}).status_code == 422
    assert client.get(path).json() == before
    assert client.post("/api/auth/logout").status_code == 200
    assert (
        client.post(
            "/api/auth/login",
            json={"username": first["username"], "password": first["password"]},
        ).status_code
        == 200
    )
    first_path = f"/api/research-runs/{first['run_id']}/v10-trial-explanations"
    assert client.get(first_path).json()["can_submit"] is False
    assert client.post(first_path, json={}).status_code == 422
print(
    "Browser mock API: anonymous, cross-owner, no-body, repeat reads and A01 lock passed; no provider calls"
)
