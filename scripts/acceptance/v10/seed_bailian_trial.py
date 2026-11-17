"""Seed a fresh dedicated first-call DB with an A01 synthetic run; no network."""

import hashlib
import io
import json
import os
import secrets
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api import research
from medical_vision_api.config import Settings
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app
from medical_vision_api.manage import apply_migrations
from medical_vision_api.v10_bailian_contract import SCORES, prepare_data

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / "storage/v10-bailian-trial"
url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database) != ("127.0.0.1", 15567, "vision_app"):
    raise SystemExit("refusing non-trial database")
engine = create_engine(url)
username = "v10_trial_" + uuid.uuid4().hex[:12]
password = secrets.token_urlsafe(24)
with engine.begin() as conn:
    if (
        conn.execute(
            text("SELECT to_regclass('public.vision_schema_version') IS NULL")
        ).scalar_one()
        is not True
    ):
        raise SystemExit("trial database is not empty")
    apply_migrations(conn, ROOT / "apps/api/migrations")
    conn.execute(
        text(
            "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
        ),
        {"id": uuid.uuid4(), "name": username, "password": hash_password(password)},
    )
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
os.environ.pop("VISION_V03_TEST_FAIL_STAGE", None)
original = research.run_stage


def fixture_stage(name, row, prior, **kwargs):
    if name == "cv":
        assert prior["prepare"]["synthetic"] is True
        return {
            "scores": SCORES,
            "model": "synthetic-v10-a01",
            "preprocessing": "synthetic-v10-a01",
        }
    return original(name, row, prior, **kwargs)


research.run_stage = fixture_stage
with TestClient(
    create_app(Settings(url), run_check_worker=False),
    headers={"Origin": "http://127.0.0.1:15173"},
) as c:
    assert (
        c.post(
            "/api/auth/login", json={"username": username, "password": password}
        ).status_code
        == 200
    )
    r = c.post("/api/image-inputs", files={"file": ("synthetic.png", png, "image/png")})
    r.raise_for_status()
    r = c.post(
        "/api/image-inputs/" + r.json()["id"] + "/confirm", json={"confirmed": True}
    )
    r.raise_for_status()
    r = c.post("/api/image-records/" + r.json()["id"] + "/run")
    r.raise_for_status()
    run = r.json()["id"]
    r = c.get("/api/research-runs/" + run)
    r.raise_for_status()
    value = r.json()
    assert value["status"] == "succeeded" and value["evidence"]["is_synthetic"] is True
    prepare_data(value["evidence"]["items"], value["evidence"]["is_synthetic"])
    assert all(x["status"] == "succeeded" for x in value["stages"])
fd = os.open(STATE / "accounts.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as out:
    json.dump({"username": username, "password": password, "run_id": run}, out)
engine.dispose()
print("Synthetic A01 Run and private account prepared; no provider call")
