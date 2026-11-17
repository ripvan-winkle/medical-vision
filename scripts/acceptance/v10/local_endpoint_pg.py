"""V10-02 integration against the dedicated local PG on 15556 only."""

import copy
import hashlib
import io
import json
import os
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api.config import Settings
from medical_vision_api.identity import hash_password
from medical_vision_api.knowledge_retrieval import retrieve_by_label
from medical_vision_api.main import create_app
from medical_vision_api.manage import apply_migrations
from medical_vision_api.v10_local_explanation import make_stub

ROOT = Path(__file__).resolve().parents[3]
secret = (ROOT / "storage/v10/db.env").read_text().strip().split("=", 1)[1]
url = f"postgresql+psycopg://vision_app:{quote(secret, safe='')}@127.0.0.1:15556/vision_app"
parsed = make_url(url)
assert (parsed.host, parsed.port, parsed.database) == ("127.0.0.1", 15556, "vision_app")
os.environ["VISION_LOCAL_HTTP"] = "1"
os.environ["VISION_TRUSTED_ORIGIN"] = "http://127.0.0.1:15173"
os.environ["VISION_IMAGE_ROOT"] = str((ROOT / "storage/v10/images").resolve())
os.environ["VISION_SAMPLE_MANIFEST"] = ""
img = io.BytesIO()
Image.new("RGB", (32, 24), "orange").save(img, "PNG")
png = img.getvalue()
os.environ["VISION_V03_TEST_IMAGE_HASHES"] = hashlib.sha256(png).hexdigest()
os.environ.pop("VISION_V03_TEST_FAIL_STAGE", None)
engine = create_engine(url)
usernames = ["v10_" + uuid.uuid4().hex for _ in range(2)]
password = uuid.uuid4().hex
with engine.begin() as conn:
    apply_migrations(conn, ROOT / "apps/api/migrations")
    for name in usernames:
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
            ),
            {"id": uuid.uuid4(), "name": name, "password": hash_password(password)},
        )
app = create_app(Settings(url), run_check_worker=False)
origin = {"Origin": "http://127.0.0.1:15173"}
with TestClient(app, headers=origin) as a, TestClient(app, headers=origin) as b:
    for client, username in ((a, usernames[0]), (b, usernames[1])):
        assert (
            client.post(
                "/api/auth/login", json={"username": username, "password": password}
            ).status_code
            == 200
        )
    response = a.post(
        "/api/image-inputs", files={"file": ("synthetic.png", png, "image/png")}
    )
    response.raise_for_status()
    response = a.post(
        "/api/image-inputs/" + response.json()["id"] + "/confirm",
        json={"confirmed": True},
    )
    response.raise_for_status()
    response = a.post("/api/image-records/" + response.json()["id"] + "/run")
    response.raise_for_status()
    run = response.json()["id"]
    result = a.get("/api/research-runs/" + run)
    result.raise_for_status()
    payload = result.json()
    assert (
        payload["status"] == "succeeded" and payload["evidence"]["is_synthetic"] is True
    )
    evidence = payload["evidence"]["items"]
    knowledge = retrieve_by_label("肺不张")
    candidate = make_stub(run, evidence, "E1", knowledge)
    body = {"focus": "E1", "candidate": candidate}
    path = "/api/research-runs/" + run + "/v10-local-check"
    statuses = {
        "owner_valid": a.post(path, json=body).status_code,
        "other_user": b.post(path, json=body).status_code,
    }
    for label, change in [
        ("cross_run", ("evidence_refs", "run_id", str(uuid.uuid4()))),
        ("altered_score", ("evidence_refs", "score", 0.9)),
        ("wrong_corpus", ("knowledge_refs", "corpus_version", "wrong")),
        ("unmatched_knowledge", ("knowledge_refs", "knowledge_id", "K2")),
    ]:
        modified = copy.deepcopy(body)
        group, key, value = change
        modified["candidate"][group][0][key] = value
        statuses[label] = a.post(path, json=modified).status_code
    modified = copy.deepcopy(body)
    modified["candidate"]["knowledge_text"] = "REVIEW_CANARY_01"
    statuses["injected_output"] = a.post(path, json=modified).status_code
    assert statuses == {
        "owner_valid": 200,
        "other_user": 404,
        "cross_run": 422,
        "altered_score": 422,
        "wrong_corpus": 422,
        "unmatched_knowledge": 422,
        "injected_output": 422,
    }
    out = {
        "environment": "dedicated synthetic local PG 127.0.0.1:15556",
        "run_synthetic": True,
        "statuses": statuses,
        "external_calls": "none: synthetic stub without configured external service",
        "note": "TestClient in-process; no frontend or deployed server",
    }
    (ROOT / "docs/acceptance/v0.10/local-endpoint-pg.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(out))
engine.dispose()
