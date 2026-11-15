"""Isolated local-process kill/restart probe; no real model or external service."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api.identity import hash_password

APP = """import os,time\nfrom pathlib import Path\nfrom medical_vision_api import research\nfrom medical_vision_api.main import create_app\noriginal=research.run_stage\ndef run_stage(name,*args,**kwargs):\n    root=Path(os.environ["VISION_C_WORK"])\n    if name == "explanation" and os.environ.get("VISION_C_HOLD") == "1":\n        (root/"holding").write_text("explanation")\n        time.sleep(60)\n    if name == "explanation" and (root/"fail").exists():\n        raise research.StageFailure("synthetic_test_failure")\n    return original(name,*args,**kwargs)\nresearch.run_stage=run_stage\napp=create_app()\n"""


def wait_for(fn, seconds=15):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        try:
            value = fn()
            if value:
                return value
        except (httpx.HTTPError, OSError):
            pass
        time.sleep(0.1)
    raise RuntimeError("timed out waiting for probe condition")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    work = args.work.resolve()
    if not work.is_dir() or any(work.iterdir()):
        raise SystemExit("--work must be an existing empty disposable directory")
    url = os.environ["VISION_V03_INTEGRATION_URL"]
    parsed = make_url(url)
    if (parsed.host, parsed.port, parsed.database) != (
        "127.0.0.1",
        15435,
        "vision_app",
    ):
        raise SystemExit("refusing non-isolated database")
    (work / "harness_app.py").write_text(APP)
    images = work / "images"
    images.mkdir(mode=0o700)
    image = BytesIO()
    Image.new("RGB", (64, 48), "blue").save(image, format="PNG")
    data = image.getvalue()
    engine = create_engine(url)
    username = "cproc_" + uuid.uuid4().hex[:12]
    password = uuid.uuid4().hex
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
            ),
            {"id": uuid.uuid4(), "name": username, "password": hash_password(password)},
        )
    env = dict(
        os.environ,
        VISION_DATABASE_URL=url,
        VISION_LOCAL_HTTP="1",
        VISION_TRUSTED_ORIGIN="http://127.0.0.1:15173",
        VISION_IMAGE_ROOT=str(images),
        VISION_SAMPLE_MANIFEST="",
        VISION_V03_TEST_IMAGE_HASHES=hashlib.sha256(data).hexdigest(),
        VISION_C_WORK=str(work),
        PYTHONPATH=str(work) + os.pathsep + os.environ["PYTHONPATH"],
    )
    env.pop("VISION_DATABASE_PASSWORD_FILE", None)
    env.pop("VISION_V03_TEST_FAIL_STAGE", None)
    log = (work / "server.log").open("w")
    process = None

    def launch(hold):
        return subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "harness_app:app",
                "--host",
                "127.0.0.1",
                "--port",
                "18185",
            ],
            env={**env, "VISION_C_HOLD": str(hold)},
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    def ready():
        try:
            return httpx.get("http://127.0.0.1:18185/api/auth/me").status_code == 401
        except httpx.HTTPError:
            return False

    try:
        process = launch(1)
        wait_for(ready)
        client = httpx.Client(
            base_url="http://127.0.0.1:18185",
            headers={"Origin": "http://127.0.0.1:15173"},
            timeout=10,
        )
        assert (
            client.post(
                "/api/auth/login", json={"username": username, "password": password}
            ).status_code
            == 200
        )

        def make_record():
            r = client.post(
                "/api/image-inputs", files={"file": ("fixture.png", data, "image/png")}
            )
            assert r.status_code == 200, r.text
            r = client.post(
                "/api/image-inputs/" + r.json()["id"] + "/confirm",
                json={"confirmed": True},
            )
            assert r.status_code == 200
            return r.json()["id"]

        record = make_record()
        start = client.post(f"/api/image-records/{record}/run")
        assert start.status_code == 200
        run_id = start.json()["id"]
        wait_for(lambda: (work / "holding").exists())
        before = client.get(f"/api/research-runs/{run_id}").json()
        assert before["status"] == "running" and before["evidence"] is not None
        assert before["stages"][3]["status"] == "running"
        process.kill()
        process.wait(timeout=10)
        assert process.returncode != 0
        process = launch(0)
        wait_for(ready)
        after = client.get(f"/api/research-runs/{run_id}").json()
        assert (
            after["status"] == "interrupted"
            and after["stages"][3]["status"] == "interrupted"
        )
        assert after["evidence"] == before["evidence"]
        key = str(uuid.uuid4())
        assert (
            client.post(
                f"/api/research-runs/{run_id}/retry", headers={"Idempotency-Key": key}
            ).status_code
            == 200
        )
        final = wait_for(
            lambda: (
                r
                if (r := client.get(f"/api/research-runs/{run_id}").json())["status"]
                == "succeeded"
                else None
            )
        )
        assert final["evidence"] == before["evidence"]
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT stage_name,status,count(*) FROM vision_research_attempts WHERE run_id=:id GROUP BY stage_name,status"
                ),
                {"id": uuid.UUID(run_id)},
            ).all()
        counts = {f"{stage}/{status}": n for stage, status, n in rows}
        assert counts == {
            "prepare/succeeded": 1,
            "cv/succeeded": 1,
            "evidence/succeeded": 1,
            "explanation/interrupted": 1,
            "explanation/succeeded": 1,
            "check/succeeded": 1,
        }
        # Prepare a separate failed synthetic run for the local browser retest.
        (work / "fail").touch()
        browser_record = make_record()
        browser_run = client.post(f"/api/image-records/{browser_record}/run").json()[
            "id"
        ]
        wait_for(
            lambda: (
                client.get(f"/api/research-runs/{browser_run}").json()["status"]
                == "failed"
            )
        )
        (work / "fail").unlink()
        (work / "browser.json").write_text(
            json.dumps(
                {
                    "username": username,
                    "password": password,
                    "record_id": browser_record,
                    "run_id": browser_run,
                    "pid": process.pid,
                }
            )
        )
        os.chmod(work / "browser.json", 0o600)
        (work / "result.json").write_text(
            json.dumps(
                {
                    "before": "running",
                    "after_restart": "interrupted",
                    "after_retry": "succeeded",
                    "same_evidence": True,
                    "attempts": counts,
                },
                indent=2,
            )
        )
        print(
            "SIGKILL -> interrupted -> same-run retry succeeded; evidence and upstream attempts preserved"
        )
        print(
            "Browser fixture ready on 127.0.0.1:18185; PID recorded in private work directory"
        )
        process = (
            None  # Caller must stop this dedicated server after browser verification.
        )
    finally:
        if process is not None:
            process.kill()
            process.wait(timeout=10)
        engine.dispose()
        log.close()


if __name__ == "__main__":
    main()
