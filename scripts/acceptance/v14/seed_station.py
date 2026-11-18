"""Seed a new 15612 station with two synthetic images and two accounts."""

import hashlib
import io
import json
import os
import secrets
import shutil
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
STATE = ROOT / "storage/v14-station"
url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database, db.username) != (
    "127.0.0.1",
    15612,
    "vision_app",
    "vision_app",
):
    raise SystemExit("dedicated v14 station required")
engine = create_engine(url)
accounts = {}
with engine.begin() as conn:
    if not conn.execute(
        text("SELECT to_regclass('public.vision_schema_version') IS NULL")
    ).scalar_one():
        raise SystemExit("refusing nonempty station")
    apply_migrations(conn, ROOT / "apps/api/migrations")
    for label in ("a", "b", "admin"):
        name = "v14_" + uuid.uuid4().hex[:12]
        password = secrets.token_urlsafe(24)
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,:role,:password)"
            ),
            {"id": uuid.uuid4(), "name": name, "role": "admin" if label == "admin" else "user", "password": hash_password(password)},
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
            "model": "synthetic-v14",
            "preprocessing": "synthetic-v14",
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
        for image in ([images[i % 2] for i in range(7)] if label == "a" else images[1:]):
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
            q = client.post(root + "/followups", json={"base":"machine", "question":"E3 的分数及胸腔积液的概念是什么？"}, headers={"Idempotency-Key":str(uuid.uuid4())})
            assert q.status_code == 202
            turn = client.get(root + "/followups").json()["items"][-1]
            answer = client.post(root + "/summary-sources",json={"kind":"answer","base":"machine","turn_id":turn["id"]}).json()["source"]
            knowledge = client.post(root + "/summary-sources",json={"kind":"knowledge","base":"machine","turn_id":turn["id"],"reference":"K3"}).json()["source"]
            head = client.get(root + "/revision-head").json()
            body = {
                "base_revision_id": None,
                "source_digest": head["source_digest"],
                "items": {
                    f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
                    for i in range(1, 6)
                },
                "note": "合成版本一",
                "summary": [answer,knowledge],
            }
            r = client.post(
                root + "/revisions",
                json=body,
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
            assert r.status_code == 201
            first = r.json()["revision"]["id"]
            body.update({"base_revision_id": first, "note": "合成版本二", "summary": [knowledge]})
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
# Add organization-only synthetic records without invoking research.
with engine.begin() as conn:
    a_id = conn.execute(text("SELECT id FROM vision_users WHERE username=:name"), {"name":accounts["a"]["username"]}).scalar_one()
    first = conn.execute(text("SELECT i.* FROM vision_image_inputs i JOIN vision_image_records r ON r.input_id=i.id WHERE r.owner_id=:owner ORDER BY r.created_at LIMIT 1"), {"owner":a_id}).mappings().one()
    # Seven A runs: retain six active and mark the last run archived.
    conn.execute(text("UPDATE vision_image_records SET archived=true WHERE id=(SELECT record_id FROM vision_research_runs WHERE id=:run)"), {"run":uuid.UUID(accounts["a"]["runs"][-1])})
    for n in range(37):
        inp,rid,storage=uuid.uuid4(),uuid.uuid4(),uuid.uuid4().hex
        shutil.copyfile(STATE / "images" / (first["storage_key"]+".png"), STATE / "images" / (storage+".png"))
        conn.execute(text("INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,:kind,:label,:view,:ih,:sh,:w,:h,:size,:storage)"), {"id":inp,"owner":a_id,"kind":first["source_kind"],"label":first["source_label"],"view":first["view_evidence"],"ih":first["input_sha256"],"sh":first["saved_sha256"],"w":first["width"],"h":first["height"],"size":first["bytes"],"storage":storage})
        conn.execute(text("INSERT INTO vision_image_records(id,owner_id,input_id,archived) VALUES(:id,:owner,:input,:archived)"), {"id":rid,"owner":a_id,"input":inp,"archived":n>=16})
fd = os.open(STATE / "accounts.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as out:
    json.dump(accounts, out)
engine.dispose()
print(
    "Synthetic station prepared: A has 22 active and 22 archived; B and admin isolated; no external request"
)
