"""Seed five isolated synthetic owners and Runs, with no provider or real CV."""

import hashlib
import io
import json
import os
import secrets
import uuid
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api import research
from medical_vision_api.config import Settings
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app
from medical_vision_api.manage import apply_migrations
from medical_vision_api.v10_bailian_contract import SCORES
from medical_vision_api.v10_trial_contract import CASES, case_data

ROOT = Path(__file__).resolve().parents[3]
browser_only = os.environ.get("VISION_V10_BROWSER_SEED") == "1"
v2_mode = os.environ.get("VISION_V10_V2_SEED") == "1"
STATE = ROOT / ("storage/v10-knowledge-v2-browser" if v2_mode and browser_only else "storage/v10-knowledge-v2" if v2_mode else "storage/v10-synthetic-browser" if browser_only else "storage/v10-synthetic-five")
url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database, db.username) != (
    "127.0.0.1",
    15571 if v2_mode and browser_only else 15570 if v2_mode else 15569 if browser_only else 15568,
    "vision_app",
    "vision_app",
):
    raise SystemExit("refusing non-isolated database")
engine = create_engine(url)
with engine.begin() as conn:
    if not conn.execute(
        text("SELECT to_regclass('public.vision_schema_version') IS NULL")
    ).scalar_one():
        raise SystemExit("database is not empty")
    apply_migrations(conn, ROOT / "apps/api/migrations")
users = {}
with engine.begin() as conn:
    for case in CASES:
        uid = uuid.uuid4()
        name = "v10_" + uuid.uuid4().hex[:12]
        password = secrets.token_urlsafe(24)
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
            ),
            {"id": uid, "name": name, "password": hash_password(password)},
        )
        users[case] = {"id": str(uid), "username": name, "password": password}
buf = io.BytesIO()
Image.new("RGB", (32, 24), "orange").save(buf, "PNG")
png = buf.getvalue()
os.environ.update(
    {
        "VISION_LOCAL_HTTP": "1",
        "VISION_TRUSTED_ORIGIN": "http://127.0.0.1:15173",
        "VISION_IMAGE_ROOT": str((STATE / "images").resolve()),
        "VISION_SAMPLE_MANIFEST": "",
        "VISION_V03_TEST_IMAGE_HASHES": hashlib.sha256(png).hexdigest(),
    }
)
original_stage = research.run_stage


def fixture_stage(name, row, prior, **kwargs):
    if name == "cv":
        assert prior["prepare"]["synthetic"] is True
        return {
            "scores": SCORES,
            "model": "synthetic-five",
            "preprocessing": "synthetic-five",
        }
    return original_stage(name, row, prior, **kwargs)


research.run_stage = fixture_stage
original_send = httpx.Client.send


def only_local(self, request, **kwargs):
    if request.url.host != "testserver":
        raise RuntimeError("network is forbidden in synthetic seeding")
    return original_send(self, request, **kwargs)


httpx.Client.send = only_local
for case, account in users.items():
    with TestClient(
        create_app(Settings(url), run_check_worker=False),
        headers={"Origin": "http://127.0.0.1:15173"},
    ) as client:
        response = client.post(
            "/api/auth/login",
            json={"username": account["username"], "password": account["password"]},
        )
        response.raise_for_status()
        response = client.post(
            "/api/image-inputs", files={"file": ("synthetic.png", png, "image/png")}
        )
        response.raise_for_status()
        response = client.post(
            "/api/image-inputs/" + response.json()["id"] + "/confirm",
            json={"confirmed": True},
        )
        response.raise_for_status()
        response = client.post("/api/image-records/" + response.json()["id"] + "/run")
        response.raise_for_status()
        run = response.json()["id"]
        response = client.get("/api/research-runs/" + run)
        response.raise_for_status()
        value = response.json()
        assert value["status"] == "succeeded"
        case_data(
            case,
            value["evidence"]["items"],
            value["evidence"]["is_synthetic"],
            allow_existing_a01=True,
        )
        account["run_id"] = run
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO vision_v10_trial_bindings(case_id,run_id,owner_id) VALUES(:case,:run,:owner)"
                ),
                {
                    "case": case,
                    "run": uuid.UUID(run),
                    "owner": uuid.UUID(account["id"]),
                },
            )
fd = os.open(STATE / "accounts.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as out:
    json.dump(users, out)
engine.dispose()
print("Five separate synthetic users and Runs seeded; no external calls")
