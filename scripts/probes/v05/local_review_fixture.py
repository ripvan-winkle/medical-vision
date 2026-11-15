"""Create only synthetic v0.5 B fixtures in explicitly isolated PostgreSQL."""

import argparse
import hashlib
import json
import os
import uuid
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api.config import Settings
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True, type=Path)
    args = parser.parse_args()
    root = args.work.resolve()
    if not root.is_dir() or any(root.iterdir()):
        raise SystemExit("--work must be an existing empty disposable directory")
    url = os.environ["VISION_V03_INTEGRATION_URL"]
    parsed = make_url(url)
    if (parsed.host, parsed.port, parsed.database) != (
        "127.0.0.1",
        15435,
        "vision_app",
    ):
        raise SystemExit("refusing non-isolated database")
    images = root / "images"
    images.mkdir(mode=0o700)
    buf = BytesIO()
    Image.new("RGB", (64, 48), "blue").save(buf, format="PNG")
    data = buf.getvalue()
    digest = hashlib.sha256(data).hexdigest()
    os.environ.update(
        VISION_LOCAL_HTTP="1",
        VISION_TRUSTED_ORIGIN="http://127.0.0.1:15173",
        VISION_IMAGE_ROOT=str(images),
        VISION_SAMPLE_MANIFEST="",
        VISION_V03_TEST_IMAGE_HASHES=digest,
    )
    os.environ.pop("VISION_V03_TEST_FAIL_STAGE", None)
    engine = create_engine(url)
    user, password = "btest_" + uuid.uuid4().hex[:12], uuid.uuid4().hex
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:u,'user',:p)"
            ),
            {"id": uuid.uuid4(), "u": user, "p": hash_password(password)},
        )
    with TestClient(
        create_app(Settings(url)), headers={"Origin": "http://127.0.0.1:15173"}
    ) as client:
        assert (
            client.post(
                "/api/auth/login", json={"username": user, "password": password}
            ).status_code
            == 200
        )

        def create_run():
            response = client.post(
                "/api/image-inputs",
                files={"file": ("synthetic.png", data, "image/png")},
            )
            assert response.status_code == 200
            response = client.post(
                "/api/image-inputs/" + response.json()["id"] + "/confirm",
                json={"confirmed": True},
            )
            assert response.status_code == 200
            record = response.json()["id"]
            response = client.post("/api/image-records/" + record + "/run")
            assert response.status_code == 200
            return record, response.json()["id"]

        record, run = create_run()
        assert client.get("/api/research-runs/" + run).json()["status"] == "succeeded"
        os.environ["VISION_V03_TEST_FAIL_STAGE"] = "explanation"
        _, failed = create_run()
        assert client.get("/api/research-runs/" + failed).json()["status"] == "failed"
        os.environ.pop("VISION_V03_TEST_FAIL_STAGE")
    path = root / "browser.json"
    path.write_text(
        json.dumps(
            {
                "username": user,
                "password": password,
                "record": record,
                "run": run,
                "failure": failed,
                "digest": digest,
            }
        )
    )
    os.chmod(path, 0o600)
    engine.dispose()
    print("Synthetic fixtures ready; credentials stored in the private work directory.")


if __name__ == "__main__":
    main()
