"""Opt-in C-package API tests. Only connects to the explicitly isolated PG."""

import hashlib
import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from medical_vision_api import image_routes
from medical_vision_api.config import Settings
from medical_vision_api.explainer import ExplainerConfig
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app
from medical_vision_api.research import ExplanationService


@pytest.fixture
def context(tmp_path, monkeypatch):
    url = os.environ.get("VISION_V03_INTEGRATION_URL")
    if not url:
        pytest.skip("requires isolated PG on 15435")
    parsed = make_url(url)
    assert (parsed.host, parsed.port, parsed.database) == (
        "127.0.0.1",
        15435,
        "vision_app",
    )
    buf = BytesIO()
    Image.new("RGB", (32, 24), "orange").save(buf, format="PNG")
    data = buf.getvalue()
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", "")
    monkeypatch.setenv("VISION_V03_TEST_IMAGE_HASHES", hashlib.sha256(data).hexdigest())
    monkeypatch.delenv("VISION_V03_TEST_FAIL_STAGE", raising=False)
    engine = create_engine(url)
    password = "synthetic-pass-123"
    names = ["c_" + uuid.uuid4().hex[:12] for _ in range(3)]
    with engine.begin() as conn:
        for name, role in zip(names, ["user", "user", "admin"], strict=True):
            conn.execute(
                text(
                    "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,:role,:password)"
                ),
                {
                    "id": uuid.uuid4(),
                    "name": name,
                    "role": role,
                    "password": hash_password(password),
                },
            )
    mode = {"value": "success"}
    calls = []

    def handler(request):
        calls.append(request)
        if mode["value"] == "timeout":
            raise httpx.ReadTimeout("simulated")
        if mode["value"] == "format":
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"finish_reason": "stop", "message": {"content": "bad json"}}
                    ]
                },
            )
        payload = json.loads(json.loads(request.content)["messages"][1]["content"])
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    "items": [
                                        {**item, "text": "模拟解释"}
                                        for item in payload["evidence"]
                                    ]
                                },
                                ensure_ascii=False,
                            )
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
    with (
        TestClient(
            create_app(
                Settings(url), explanation_service=service, run_check_worker=False
            ),
            headers={"Origin": "http://127.0.0.1:15173"},
        ) as a,
        TestClient(
            create_app(
                Settings(url), explanation_service=service, run_check_worker=False
            ),
            headers={"Origin": "http://127.0.0.1:15173"},
        ) as b,
        TestClient(
            create_app(
                Settings(url), explanation_service=service, run_check_worker=False
            ),
            headers={"Origin": "http://127.0.0.1:15173"},
        ) as admin,
    ):
        for client, name in zip((a, b, admin), names, strict=True):
            assert (
                client.post(
                    "/api/auth/login", json={"username": name, "password": password}
                ).status_code
                == 200
            )
        yield {
            "a": a,
            "b": b,
            "admin": admin,
            "engine": engine,
            "mode": mode,
            "calls": calls,
            "data": data,
            "tmp": tmp_path,
        }
    engine.dispose()


def stage(ctx):
    response = ctx["a"].post(
        "/api/image-inputs", files={"file": ("fixture.png", ctx["data"], "image/png")}
    )
    assert response.status_code == 200, response.text
    input_id = response.json()["id"]
    result = ctx["a"].post(
        f"/api/image-inputs/{input_id}/confirm", json={"confirmed": True}
    )
    assert result.status_code == 200
    return input_id, result.json()["id"]


def test_api_file_and_database_write_failures_leave_no_usable_record(
    context, monkeypatch
):
    ctx = context
    with ctx["engine"].connect() as conn:
        before = conn.execute(
            text("SELECT count(*) FROM vision_image_inputs")
        ).scalar_one()
    original = image_routes.os.replace

    def fail_replace(*args):
        raise OSError("injected write error")

    monkeypatch.setattr(image_routes.os, "replace", fail_replace)
    r = ctx["a"].post(
        "/api/image-inputs", files={"file": ("fixture.png", ctx["data"], "image/png")}
    )
    assert r.status_code == 503 and not list(ctx["tmp"].iterdir())
    monkeypatch.setattr(image_routes.os, "replace", original)

    def fail_insert(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO vision_image_inputs"):
            raise SQLAlchemyError("injected database error")

    target = ctx["a"].app.state.engine
    event.listen(target, "before_cursor_execute", fail_insert)
    try:
        r = ctx["a"].post(
            "/api/image-inputs",
            files={"file": ("fixture.png", ctx["data"], "image/png")},
        )
        assert r.status_code == 503 and not list(ctx["tmp"].iterdir())
    finally:
        event.remove(target, "before_cursor_execute", fail_insert)
    with ctx["engine"].connect() as conn:
        assert (
            conn.execute(text("SELECT count(*) FROM vision_image_inputs")).scalar_one()
            == before
        )


@pytest.mark.parametrize(
    "failure,code",
    [("timeout", "explanation_timeout"), ("format", "explanation_content_json")],
)
def test_api_failure_retry_preserves_evidence_and_owner_isolation(
    context, failure, code
):
    ctx = context
    input_id, record_id = stage(ctx)
    ctx["mode"]["value"] = failure
    started = ctx["a"].post(f"/api/image-records/{record_id}/run")
    assert started.status_code == 200
    run_id = started.json()["id"]
    initial = ctx["a"].get(f"/api/research-runs/{run_id}").json()
    assert initial["status"] == "failed" and initial["stages"][3]["error_code"] == code
    assert initial["evidence"] is not None
    for other in (ctx["b"], ctx["admin"]):
        assert other.get(f"/api/image-inputs/{input_id}").status_code == 404
        assert other.get(f"/api/image-records/{record_id}").status_code == 404
        assert other.get(f"/api/research-runs/{run_id}").status_code == 404
        assert (
            other.post(
                f"/api/research-runs/{run_id}/retry",
                headers={"Idempotency-Key": str(uuid.uuid4())},
            ).status_code
            == 404
        )
    ctx["mode"]["value"] = "success"
    key = str(uuid.uuid4())
    r = ctx["a"].post(
        f"/api/research-runs/{run_id}/retry", headers={"Idempotency-Key": key}
    )
    assert r.status_code == 200
    assert (
        ctx["a"]
        .post(f"/api/research-runs/{run_id}/retry", headers={"Idempotency-Key": key})
        .status_code
        == 200
    )
    final = ctx["a"].get(f"/api/research-runs/{run_id}").json()
    assert final["status"] == "succeeded" and final["evidence"] == initial["evidence"]
    with ctx["engine"].connect() as conn:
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
        "explanation": 2,
        "check": 1,
    }


@pytest.mark.parametrize("same_key", [True, False])
def test_concurrent_retries_do_not_duplicate_upstream(context, same_key):
    ctx = context
    _, record_id = stage(ctx)
    ctx["mode"]["value"] = "timeout"
    run_id = ctx["a"].post(f"/api/image-records/{record_id}/run").json()["id"]
    ctx["mode"]["value"] = "success"
    first = str(uuid.uuid4())
    keys = [first, first if same_key else str(uuid.uuid4())]

    def retry(key):
        return (
            ctx["a"]
            .post(
                f"/api/research-runs/{run_id}/retry", headers={"Idempotency-Key": key}
            )
            .status_code
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(retry, keys)) == [200, 200]
    result = ctx["a"].get(f"/api/research-runs/{run_id}").json()
    assert result["status"] == "succeeded"
    with ctx["engine"].connect() as conn:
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
        "explanation": 2,
        "check": 1,
    }


def test_api_run_write_failure_and_concurrent_start(context):
    ctx = context
    _, record_id = stage(ctx)

    def fail_insert(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().startswith("INSERT INTO vision_research_runs"):
            raise SQLAlchemyError("injected run write failure")

    target = ctx["a"].app.state.engine
    event.listen(target, "before_cursor_execute", fail_insert)
    try:
        assert ctx["a"].post(f"/api/image-records/{record_id}/run").status_code == 503
    finally:
        event.remove(target, "before_cursor_execute", fail_insert)
    assert ctx["a"].get(f"/api/image-records/{record_id}/run").json()["id"] is None

    def start(_):
        return ctx["a"].post(f"/api/image-records/{record_id}/run")

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(start, range(2)))
    assert [r.status_code for r in responses] == [200, 200]
    assert responses[0].json()["id"] == responses[1].json()["id"]
    run_id = responses[0].json()["id"]
    assert ctx["a"].get(f"/api/research-runs/{run_id}").json()["status"] == "succeeded"
    with ctx["engine"].connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM vision_research_attempts WHERE run_id=:id"),
                {"id": uuid.UUID(run_id)},
            ).scalar_one()
            == 5
        )


def test_evidence_write_failure_never_shows_success_and_can_resume(context):
    ctx = context
    _, record_id = stage(ctx)

    def fail_evidence(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO vision_research_evidence"):
            raise SQLAlchemyError("injected evidence write failure")

    target = ctx["a"].app.state.engine
    event.listen(target, "before_cursor_execute", fail_evidence)
    try:
        response = ctx["a"].post(f"/api/image-records/{record_id}/run")
        assert response.status_code == 200
    finally:
        event.remove(target, "before_cursor_execute", fail_evidence)
    run_id = response.json()["id"]
    failed = ctx["a"].get(f"/api/research-runs/{run_id}").json()
    assert failed["status"] == "failed" and failed["evidence"] is None
    assert [s["status"] for s in failed["stages"]] == [
        "succeeded",
        "succeeded",
        "failed",
        "queued",
        "queued",
    ]
    assert (
        ctx["a"]
        .post(
            f"/api/research-runs/{run_id}/retry",
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        .status_code
        == 200
    )
    result = ctx["a"].get(f"/api/research-runs/{run_id}").json()
    assert result["status"] == "succeeded" and result["evidence"] is not None
    with ctx["engine"].connect() as conn:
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
        "evidence": 2,
        "explanation": 1,
        "check": 1,
    }
