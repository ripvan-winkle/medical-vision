"""Opt-in local v0.4 B matrix; isolated DB and approved local files only.

Set VISION_V03_INTEGRATION_URL, VISION_V03_CV_PYTHON, VISION_V03_CV_MANIFEST,
VISION_V03_CV_WEIGHTS and pass an empty disposable directory as --work.
Writes only to that directory and the explicitly checked isolated database.
"""

import argparse
import hashlib
import json
import os
import time
import uuid
from io import BytesIO
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api.config import Settings
from medical_vision_api.explainer import ExplainerConfig
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app
from medical_vision_api.research import ExplanationService

ROOT = Path(__file__).resolve().parents[3]
SAMPLES = ROOT / "data/samples/approved"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True, type=Path)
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
    os.environ["VISION_LOCAL_HTTP"] = "1"
    os.environ["VISION_TRUSTED_ORIGIN"] = "http://127.0.0.1:15173"
    os.environ["VISION_SAMPLE_MANIFEST"] = str(SAMPLES / "manifest.json")
    os.environ["VISION_IMAGE_ROOT"] = str(work)
    os.environ.pop("VISION_V03_TEST_IMAGE_HASHES", None)
    os.environ.pop("VISION_V03_TEST_FAIL_STAGE", None)
    catalog = json.loads((SAMPLES / "manifest.json").read_text())
    assert len(catalog) == 5 and all(item["approved"] is True for item in catalog)
    raw = {}
    for item in catalog:
        path = SAMPLES / item["path"]
        data = path.read_bytes()
        assert sha(data) == item["sha256"]
        raw[item["id"]] = data
    derived = {}
    for name, sample, fmt, options in (
        ("upload-png-from-2", "sample-2", "PNG", {}),
        ("upload-jpeg-from-3", "sample-3", "JPEG", {"quality": 95, "subsampling": 0}),
    ):
        output = BytesIO()
        with Image.open(BytesIO(raw[sample])) as image:
            image.convert("RGB").save(output, format=fmt, **options)
        derived[name] = output.getvalue()
    engine = create_engine(url)
    username, password = "v04_b_" + uuid.uuid4().hex[:12], uuid.uuid4().hex
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
            ),
            {"id": uuid.uuid4(), "name": username, "password": hash_password(password)},
        )
    requests = []

    def handler(request):
        payload = json.loads(json.loads(request.content)["messages"][1]["content"])
        assert len(payload["evidence"]) == 5
        assert all(
            set(item) == {"reference", "label", "score"} for item in payload["evidence"]
        )
        requests.append(payload)
        items = [
            {**item, "text": "本地替身解释，仅供流程验证。"}
            for item in payload["evidence"]
        ]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps({"items": items}, ensure_ascii=False)
                        },
                    }
                ]
            },
        )

    service = ExplanationService(
        ExplainerConfig(
            "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
            "fake-model",
            "fake-key",
        ),
        authorized=True,
        transport=httpx.MockTransport(handler),
        source="test_transport",
    )
    app = create_app(Settings(url), explanation_service=service)
    results = []
    with TestClient(app, headers={"Origin": "http://127.0.0.1:15173"}) as client:
        login = client.post(
            "/api/auth/login", json={"username": username, "password": password}
        )
        assert login.status_code == 200, login.text
        available = client.get("/api/samples").json()
        assert len(available) == 5 and all(item["available"] for item in available)
        for name in [f"sample-{i}" for i in range(1, 6)] + list(derived):
            before_calls = len(requests)
            with engine.connect() as conn:
                before_runs = conn.execute(
                    text("SELECT count(*) FROM vision_research_runs")
                ).scalar_one()
            if name.startswith("sample-"):
                staged = client.post("/api/image-inputs", data={"sample_id": name})
                input_data = raw[name]
            else:
                input_data = derived[name]
                staged = client.post(
                    "/api/image-inputs",
                    files={"file": (name, input_data, "application/octet-stream")},
                )
            assert staged.status_code == 200, staged.text
            input_id = staged.json()["id"]
            assert client.get(f"/api/image-inputs/{input_id}/image").status_code == 200
            confirmation = client.post(
                f"/api/image-inputs/{input_id}/confirm", json={"confirmed": True}
            )
            assert confirmation.status_code == 200, confirmation.text
            record_id = confirmation.json()["id"]
            assert (
                client.post(
                    f"/api/image-inputs/{input_id}/confirm", json={"confirmed": True}
                ).json()["id"]
                == record_id
            )
            detail = client.get(f"/api/image-records/{record_id}").json()
            assert detail["input_sha256"] == sha(input_data)
            assert (
                sha(client.get(f"/api/image-records/{record_id}/image").content)
                == detail["saved_sha256"]
            )
            with engine.connect() as conn:
                assert (
                    conn.execute(
                        text("SELECT count(*) FROM vision_research_runs")
                    ).scalar_one()
                    == before_runs
                )
            assert len(requests) == before_calls
            started_at = time.perf_counter()
            started = client.post(f"/api/image-records/{record_id}/run")
            wall = time.perf_counter() - started_at
            assert started.status_code == 200, started.text
            run_id = started.json()["id"]
            assert (
                client.post(f"/api/image-records/{record_id}/run").json()["id"]
                == run_id
            )
            result = client.get(f"/api/research-runs/{run_id}").json()
            assert result["status"] == "succeeded", (name, result)
            assert result["record_id"] == record_id
            assert [stage["status"] for stage in result["stages"]] == ["succeeded"] * 5
            evidence = result["evidence"]
            assert (
                evidence["input_sha256"] == detail["input_sha256"]
                and evidence["saved_sha256"] == detail["saved_sha256"]
            )
            assert evidence["is_synthetic"] is False
            assert evidence["model_version"] == "v0.15-five-label-cnn-v2"
            assert (
                evidence["preprocessing_version"] == "grayscale-bilinear-224-div255-v1"
            )
            assert len(evidence["items"]) == 5 and all(
                item["score"] is not None for item in evidence["items"]
            )
            assert result["stages"][3]["result"]["source"] == "test_transport"
            assert result["stages"][4]["result"]["issues"] == []
            assert (
                len(requests) == before_calls + 1
                and requests[-1]["evidence"] == evidence["items"]
            )
            assert (
                client.get(f"/api/image-records/{record_id}/run").json()["id"] == run_id
            )
            with engine.connect() as conn:
                durations = dict(
                    conn.execute(
                        text(
                            "SELECT stage_name,extract(epoch from finished_at-started_at) FROM vision_research_attempts WHERE run_id=:id"
                        ),
                        {"id": uuid.UUID(run_id)},
                    ).all()
                )
                assert (
                    conn.execute(
                        text(
                            "SELECT count(*) FROM vision_research_evidence WHERE run_id=:id"
                        ),
                        {"id": uuid.UUID(run_id)},
                    ).scalar_one()
                    == 1
                )
            results.append(
                {
                    "input": name,
                    "record_id": record_id,
                    "run_id": run_id,
                    "input_sha256": detail["input_sha256"],
                    "saved_sha256": detail["saved_sha256"],
                    "model": evidence["model_version"],
                    "preprocessing": evidence["preprocessing_version"],
                    "scores": [x["score"] for x in evidence["items"]],
                    "stage_seconds": {k: float(v) for k, v in durations.items()},
                    "start_wall_seconds": round(wall, 4),
                    "explanation_source": "test_transport",
                    "status": result["status"],
                }
            )
            print(name, "OK", f"cv={durations['cv']:.3f}s", flush=True)
    assert (
        len({x["record_id"] for x in results})
        == len({x["run_id"] for x in results})
        == 7
    )
    (work / "results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n"
    )
    engine.dispose()


if __name__ == "__main__":
    main()
