"""Explicit Lead-only execution helper. Never run during offline Dev validation."""

import json
import os
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / "storage/v10-bailian-trial"
if os.environ.get("VISION_BAILIAN_EXECUTE_ONCE") != "YES":
    raise SystemExit("Explicit VISION_BAILIAN_EXECUTE_ONCE=YES is required")
account = json.loads((STATE / "accounts.json").read_text())
output = STATE / "first-response.json"
# Exclusive creation prevents silent re-use; the DB also blocks repeated sends.
fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as target:
    try:
        with httpx.Client(
            base_url="http://127.0.0.1:18224",
            headers={"Origin": "http://127.0.0.1:15173"},
            trust_env=False,
            timeout=45,
            follow_redirects=False,
        ) as client:
            login = client.post(
                "/api/auth/login",
                json={"username": account["username"], "password": account["password"]},
            )
            login.raise_for_status()
            response = client.post(
                "/api/research-runs/" + account["run_id"] + "/v10-bailian-attempt",
                json={},
            )
            try:
                body = response.json()
            except ValueError:
                body = {"code": "operator_response_invalid"}
            json.dump(
                {"operator_http_status": response.status_code, "result": body},
                target,
                ensure_ascii=False,
                indent=2,
            )
            target.flush()
            os.fsync(target.fileno())
            print(
                "Response retained in private first-response.json; inspect and review locally."
            )
    except httpx.HTTPError:
        json.dump(
            {
                "status": "operator_connection_unknown",
                "instruction": "inspect durable trial record; do not retry automatically",
            },
            target,
        )
        target.flush()
        os.fsync(target.fileno())
        raise SystemExit(
            "Operator result unknown; inspect durable record before any decision."
        ) from None
