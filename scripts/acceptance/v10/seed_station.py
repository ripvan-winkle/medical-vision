"""Create synthetic-only users and runs for the isolated V10-03 station."""

import hashlib
import io
import json
import os
import secrets
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api.config import Settings
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app

ROOT = Path(__file__).resolve().parents[3]
secret = (ROOT / "storage/v10/db.env").read_text().strip().split("=", 1)[1]
url = f"postgresql+psycopg://vision_app:{quote(secret, safe='')}@127.0.0.1:15556/vision_app"
db = make_url(url)
assert (db.host, db.port, db.database) == ("127.0.0.1", 15556, "vision_app")
os.environ.update(
    {
        "VISION_LOCAL_HTTP": "1",
        "VISION_TRUSTED_ORIGIN": "http://127.0.0.1:15173",
        "VISION_IMAGE_ROOT": str((ROOT / "storage/v10/images").resolve()),
        "VISION_SAMPLE_MANIFEST": "",
    }
)
b = io.BytesIO()
Image.new("RGB", (32, 24), "orange").save(b, "PNG")
png = b.getvalue()
os.environ["VISION_V03_TEST_IMAGE_HASHES"] = hashlib.sha256(png).hexdigest()
accounts = {
    key: {
        "username": "v10_" + uuid.uuid4().hex[:12],
        "password": secrets.token_urlsafe(20),
    }
    for key in ("a", "b")
}
engine = create_engine(url)
with engine.begin() as conn:
    for value in accounts.values():
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
            ),
            {
                "id": uuid.uuid4(),
                "name": value["username"],
                "password": hash_password(value["password"]),
            },
        )
with TestClient(
    create_app(Settings(url), run_check_worker=False),
    headers={"Origin": "http://127.0.0.1:15173"},
) as client:
    assert client.post("/api/auth/login", json=accounts["a"]).status_code == 200
    runs = []
    for _ in range(2):
        x = client.post(
            "/api/image-inputs", files={"file": ("synthetic.png", png, "image/png")}
        )
        x.raise_for_status()
        x = client.post(
            "/api/image-inputs/" + x.json()["id"] + "/confirm", json={"confirmed": True}
        )
        x.raise_for_status()
        x = client.post("/api/image-records/" + x.json()["id"] + "/run")
        x.raise_for_status()
        rid = x.json()["id"]
        result = client.get("/api/research-runs/" + rid).json()
        assert (
            result["status"] == "succeeded"
            and result["evidence"]["is_synthetic"] is True
        )
        runs.append(rid)
accounts["runs"] = runs
p = ROOT / "storage/v10/accounts.json"
p.write_text(json.dumps(accounts, ensure_ascii=False, indent=2))
p.chmod(0o600)
(ROOT / "storage/v10/test-image-sha256").write_text(hashlib.sha256(png).hexdigest())
print("created two synthetic runs and two private test accounts")
engine.dispose()
