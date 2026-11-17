"""Seed a new 15592 station with two synthetic images and two accounts."""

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

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / "storage/v12-station"
url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database, db.username) != (
    "127.0.0.1",
    15592,
    "vision_app",
    "vision_app",
):
    raise SystemExit("dedicated v12 station required")
engine = create_engine(url)
accounts = {}
with engine.begin() as conn:
    if not conn.execute(
        text("SELECT to_regclass('public.vision_schema_version') IS NULL")
    ).scalar_one():
        raise SystemExit("refusing nonempty station")
    apply_migrations(conn, ROOT / "apps/api/migrations")
    for label in ("a", "b"):
        name = "v12_" + uuid.uuid4().hex[:12]
        password = secrets.token_urlsafe(24)
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
            ),
            {"id": uuid.uuid4(), "name": name, "password": hash_password(password)},
        )
        accounts[label] = {"username": name, "password": password, "runs": []}
images = []
for color in ("orange", "blue"):
    buf = io.BytesIO()
    Image.new("RGB", (32, 24), color).save(buf, "PNG")
    images.append(buf.getvalue())
os.environ.update(
    {
        "VISION_LOCAL_HTTP": "1",
        "VISION_TRUSTED_ORIGIN": "http://127.0.0.1:15173",
        "VISION_IMAGE_ROOT": str((STATE / "images").resolve()),
        "VISION_SAMPLE_MANIFEST": "",
        "VISION_V03_TEST_IMAGE_HASHES": ",".join(
            hashlib.sha256(x).hexdigest() for x in images
        ),
    }
)
original = research.run_stage


def fake_stage(name, row, prior, **kwargs):
    if name == "cv":
        assert prior["prepare"]["synthetic"] is True
        return {
            "scores": [0.124857, 0.3, None, 0.7, 0.9],
            "model": "synthetic-v12",
            "preprocessing": "synthetic-v12",
        }
    return original(name, row, prior, **kwargs)


research.run_stage = fake_stage
original_send = httpx.Client.send


def only_local(self, request, **kwargs):
    if request.url.host != "testserver":
        raise RuntimeError("external HTTP forbidden")
    return original_send(self, request, **kwargs)


httpx.Client.send = only_local
for label in ("a", "b"):
    account = accounts[label]
    with TestClient(
        create_app(Settings(url), run_check_worker=False),
        headers={"Origin": "http://127.0.0.1:15173"},
    ) as client:
        assert (
            client.post(
                "/api/auth/login",
                json={"username": account["username"], "password": account["password"]},
            ).status_code
            == 200
        )
        for image in images if label == "a" else images[1:]:
            r = client.post(
                "/api/image-inputs",
                files={"file": ("synthetic.png", image, "image/png")},
            )
            r.raise_for_status()
            r = client.post(
                f"/api/image-inputs/{r.json()['id']}/confirm", json={"confirmed": True}
            )
            r.raise_for_status()
            r = client.post(f"/api/image-records/{r.json()['id']}/run")
            r.raise_for_status()
            run = r.json()["id"]
            assert (
                client.get(f"/api/research-runs/{run}").json()["status"] == "succeeded"
            )
            account["runs"].append(run)
        if label == "a":
            root = f"/api/research-runs/{account['runs'][0]}"
            head = client.get(root + "/revision-head").json()
            body = {
                "base_revision_id": None,
                "source_digest": head["source_digest"],
                "items": {
                    f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
                    for i in range(1, 6)
                },
                "note": "合成版本一",
            }
            r = client.post(
                root + "/revisions",
                json=body,
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
            assert r.status_code == 201
            first = r.json()["revision"]["id"]
            body.update({"base_revision_id": first, "note": "合成版本二"})
            r = client.post(
                root + "/revisions",
                json=body,
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
            assert r.status_code == 201
            account["revisions"] = [first, r.json()["revision"]["id"]]
            base_key = client.get(root + "/followups").json()["body_key"]
            legacy = {
                "text": "旧版合成回答：该分数未经校准。",
                "references": ["E1"],
                "focus": "E1",
            }
            with engine.begin() as conn:
                owner = conn.execute(
                    text("SELECT owner_id FROM vision_research_runs WHERE id=:id"),
                    {"id": uuid.UUID(account["runs"][0])},
                ).scalar_one()
                conn.execute(
                    text(
                        "INSERT INTO vision_followup_turns(id,owner_id,run_id,body_key,operation_id,question,fingerprint,status,answer,focus) VALUES(:id,:owner,:run,:key,:op,'旧版合成问题','legacy-v11-frozen','succeeded',CAST(:answer AS jsonb),'E1')"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "owner": owner,
                        "run": uuid.UUID(account["runs"][0]),
                        "key": base_key,
                        "op": uuid.uuid4(),
                        "answer": json.dumps(legacy, ensure_ascii=False),
                    },
                )
fd = os.open(STATE / "accounts.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as out:
    json.dump(accounts, out)
engine.dispose()
print(
    "Two synthetic images, two users, three Runs and two immutable revisions prepared; no external request"
)
