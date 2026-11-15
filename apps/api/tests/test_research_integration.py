"""Opt-in integration tests; requires only the explicitly designated isolated port 15435."""

import hashlib
import json
import os
import uuid
from io import BytesIO

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api.config import Settings
from medical_vision_api.explainer import ExplainerConfig
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app
from medical_vision_api.research import ExplanationService


@pytest.fixture
def database():
    url = os.environ.get("VISION_V03_INTEGRATION_URL")
    if not url:
        pytest.skip("requires isolated integration PostgreSQL")
    parsed = make_url(url)
    if (
        parsed.host != "127.0.0.1"
        or parsed.port != 15435
        or parsed.database != "vision_app"
    ):
        pytest.fail("refusing non-isolated database")
    engine = create_engine(url)
    yield url, engine
    engine.dispose()


@pytest.mark.parametrize("initial_failure", ["none", "status", "timeout"])
def test_full_run_injected_mock_and_retry(
    database, tmp_path, monkeypatch, initial_failure
):
    url, engine = database
    image = BytesIO()
    Image.new("RGB", (24, 16), "blue").save(image, format="PNG")
    data = image.getvalue()
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", "")
    monkeypatch.setenv("VISION_V03_TEST_IMAGE_HASHES", hashlib.sha256(data).hexdigest())
    monkeypatch.delenv("VISION_V03_TEST_FAIL_STAGE", raising=False)
    user = "v03_" + uuid.uuid4().hex[:12]
    password = "synthetic-test-pass"
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
            ),
            {"id": uuid.uuid4(), "name": user, "password": hash_password(password)},
        )
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1 and initial_failure == "status":
            return httpx.Response(503, text="private upstream diagnostics")
        if len(calls) == 1 and initial_failure == "timeout":
            raise httpx.ReadTimeout("private upstream diagnostics")
        payload = json.loads(json.loads(request.content)["messages"][1]["content"])
        assert len(payload["evidence"]) == 5
        assert all(
            set(item) == {"reference", "label", "score"} for item in payload["evidence"]
        )
        assert b"synthetic.png" not in request.content
        items = [{**item, "text": "合成解释文本"} for item in payload["evidence"]]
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
    with TestClient(app, headers={"Origin": "http://127.0.0.1:15173"}) as client:
        assert (
            client.post(
                "/api/auth/login", json={"username": user, "password": password}
            ).status_code
            == 200
        )
        staged = client.post(
            "/api/image-inputs", files={"file": ("synthetic.png", data, "image/png")}
        )
        assert staged.status_code == 200, staged.text
        record = client.post(
            "/api/image-inputs/" + staged.json()["id"] + "/confirm",
            json={"confirmed": True},
        )
        assert record.status_code == 200
        started = client.post("/api/image-records/" + record.json()["id"] + "/run")
        assert started.status_code == 200, started.text
        run_id = started.json()["id"]
        initial = client.get("/api/research-runs/" + run_id).json()
        assert initial["evidence"] is not None
        evidence = initial["evidence"]
        if initial_failure != "none":
            assert initial["status"] == "failed"
            assert [x["status"] for x in initial["stages"]] == [
                "succeeded",
                "succeeded",
                "succeeded",
                "failed",
                "queued",
            ]
            assert initial["stages"][3]["error_code"] == (
                "explanation_timeout"
                if initial_failure == "timeout"
                else "explanation_unavailable"
            )
            assert (
                client.post(
                    "/api/research-runs/" + run_id + "/retry",
                    headers={"Idempotency-Key": str(uuid.uuid4())},
                ).status_code
                == 200
            )
        final = client.get("/api/research-runs/" + run_id).json()
        assert final["status"] == "succeeded", final
        assert final["evidence"] == evidence
        explanation = final["stages"][3]["result"]
        assert (
            explanation["source"] == "test_transport"
            and explanation["provider"] == "aliyun-bailian-beijing"
        )
        assert explanation["model"] == "fake-model" and explanation["prompt_version"]
        assert final["stages"][4]["result"]["issues"] == []
        assert len(calls) == (1 if initial_failure == "none" else 2)
    with engine.connect() as conn:
        counts = dict(
            conn.execute(
                text(
                    "SELECT stage_name,count(*) FROM vision_research_attempts WHERE run_id=:id GROUP BY stage_name"
                ),
                {"id": uuid.UUID(run_id)},
            ).all()
        )
    assert counts == {
        "prepare": 1,
        "cv": 1,
        "evidence": 1,
        "explanation": 1 if initial_failure == "none" else 2,
        "check": 1,
    }


def test_default_application_never_calls_external_adapter(
    database, tmp_path, monkeypatch
):
    from medical_vision_api import research

    url, engine = database
    image = BytesIO()
    Image.new("RGB", (12, 12), "red").save(image, format="PNG")
    data = image.getvalue()
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", "")
    monkeypatch.delenv("VISION_V03_TEST_IMAGE_HASHES", raising=False)
    monkeypatch.setenv("VISION_EXPLAINER_API_KEY", "test-only-not-a-secret")
    monkeypatch.setenv("VISION_EXPLAINER_MODEL", "unused-model")
    monkeypatch.setenv(
        "VISION_EXPLAINER_BASE_URL",
        "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
    )
    monkeypatch.setattr(
        research,
        "run_cv",
        lambda row: {
            "scores": [0.1] * 5,
            "model": "mock-cv",
            "preprocessing": "mock-prep",
        },
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("network adapter must not be reached")

    monkeypatch.setattr(research, "explain", forbidden)
    user = "v03_" + uuid.uuid4().hex[:12]
    password = "synthetic-test-pass"
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
            ),
            {"id": uuid.uuid4(), "name": user, "password": hash_password(password)},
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
        staged = client.post(
            "/api/image-inputs", files={"file": ("synthetic.png", data, "image/png")}
        ).json()["id"]
        rid = client.post(
            "/api/image-inputs/" + staged + "/confirm", json={"confirmed": True}
        ).json()["id"]
        run = client.post("/api/image-records/" + rid + "/run").json()["id"]
        result = client.get("/api/research-runs/" + run).json()
        assert result["status"] == "failed" and result["evidence"] is not None
        assert result["stages"][3]["error_code"] == "explanation_unavailable"
