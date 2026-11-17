import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_v10_bailian_offline import db  # noqa: F401

from medical_vision_api.config import Settings
from medical_vision_api.main import create_app
from medical_vision_api.run_contract import evidence_items
from medical_vision_api.v10_bailian_contract import SCORES, ContractError
from medical_vision_api.v10_knowledge_contract_v2 import (
    approved_data,
    build_body,
    validate_output,
    verify_body,
)
from medical_vision_api.v10_knowledge_operator_v2 import submit_v2


def envelope(body):
    return {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {"content": json.dumps(body, ensure_ascii=False)},
            }
        ]
    }


@pytest.mark.parametrize(
    "case,ref",
    [("V10-A04", "K2"), ("V10-A07", "K3"), ("V10-A10", "K4"), ("V10-A13", "K5")],
)
def test_knowledge_only_contract_and_historical_defects(case, ref):
    items = evidence_items(SCORES)
    data = approved_data(case, items, True)
    assert set(data) == {"knowledge"}
    raw = json.dumps(build_body(data), ensure_ascii=False).encode()
    verify_body(raw, case, items, True)
    assert validate_output(
        envelope({"knowledge_text": "这是通用概念。", "references": [ref]}), case
    )["references"] == [ref]
    for prose in (
        "模型检测到心影增大（E2）",
        "模型检测到积液（E3）",
        "本图存在病灶。",
        "该图未发现问题。",
        "附带 ｅ９９",
        "附带 k99",
    ):
        with pytest.raises(ContractError):
            validate_output(
                envelope({"knowledge_text": prose, "references": [ref]}), case
            )
    for bad in (["E1", ref], ["K99"], []):
        with pytest.raises(ContractError):
            validate_output(
                envelope({"knowledge_text": "通用知识。", "references": bad}), case
            )
    with pytest.raises(ContractError):
        verify_body(raw + b"x", case, items, True)


def setup_binding(db, case="V10-A13"):  # noqa: F811
    with db["engine"].begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_v10_trial_bindings(case_id,run_id,owner_id) VALUES (:case,:run,:owner)"
            ),
            {"case": case, "run": db["run"], "owner": db["owner"]},
        )
    return {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "key_file": str(db["config"].key_file),
        "case": "V10-A13",
    }


def test_pending_redaction_approved_snapshot_and_owner(db):  # noqa: F811
    config = setup_binding(db)

    def handler(request):
        data = json.loads(json.loads(request.content)["messages"][1]["content"])
        assert set(data) == {"knowledge"} and data["knowledge"][0]["reference"] == "K5"
        return httpx.Response(
            200,
            json=envelope(
                {"knowledge_text": "肿块可为良性或恶性。", "references": ["K5"]}
            ),
        )

    result = submit_v2(
        db["engine"], db["owner"], db["run"], config, httpx.MockTransport(handler)
    )
    assert result["status"] == "pending_review"
    path = f"/api/research-runs/{db['run']}/v10-trial-explanations"
    with TestClient(
        create_app(Settings(db["url"]), run_check_worker=False),
        headers={"Origin": "http://127.0.0.1:15173"},
    ) as client:
        assert client.get(path).status_code == 401
        assert (
            client.post(
                "/api/auth/login",
                json={"username": db["names"][1], "password": db["password"]},
            ).status_code
            == 200
        )
        assert client.get(path).status_code == 404
        assert client.post("/api/auth/logout").status_code == 200
        assert (
            client.post(
                "/api/auth/login",
                json={"username": db["names"][0], "password": db["password"]},
            ).status_code
            == 200
        )
        pending = client.get(path).json()["items"][0]
        assert pending["status"] == "pending_review" and pending["output_text"] is None
        with db["engine"].begin() as conn:
            row = (
                conn.execute(
                    text(
                        "SELECT * FROM vision_v10_knowledge_attempts_v2 WHERE case_id='V10-A13'"
                    )
                )
                .mappings()
                .one()
            )
            conn.execute(
                text(
                    "INSERT INTO vision_v10_knowledge_approved_v2(case_id,run_id,owner_id,focus,knowledge_id,scope_sha256,source_snapshot,knowledge_text,knowledge_sha256,result_origin,review_note) VALUES(:case,:run,:owner,:focus,:knowledge,:scope,CAST(:source AS jsonb),:body,:sha,'synthetic_mock','test-only lead review')"
                ),
                {
                    "case": row["case_id"],
                    "run": row["run_id"],
                    "owner": row["owner_id"],
                    "focus": row["focus"],
                    "knowledge": row["knowledge_id"],
                    "scope": row["scope_sha256"],
                    "source": json.dumps(row["source_snapshot"]),
                    "body": row["knowledge_text"],
                    "sha": hashlib.sha256(row["knowledge_text"].encode()).hexdigest(),
                },
            )
            conn.execute(
                text(
                    "UPDATE vision_v10_knowledge_attempts_v2 SET knowledge_text='later unreviewed value' WHERE case_id='V10-A13'"
                )
            )
        approved = client.get(path).json()["items"][0]
        assert (
            approved["status"] == "approved"
            and approved["output_text"] == "肿块可为良性或恶性。"
        )
        assert approved["source_snapshot"]["excerpt"] == data_excerpt()
        # Simulate a missing attempt only in this disposable marked mock DB.
        with db["engine"].begin() as conn:
            conn.execute(
                text(
                    "DELETE FROM vision_v10_knowledge_attempts_v2 WHERE case_id='V10-A13'"
                )
            )
        assert submit_v2(
            db["engine"],
            db["owner"],
            db["run"],
            config,
            httpx.MockTransport(lambda _: pytest.fail("approved case must not send")),
        ) == {"sent": False, "status": "approved"}


def data_excerpt():
    return approved_data("V10-A13", evidence_items(SCORES), True)["knowledge"][0][
        "excerpt"
    ]


def test_invalid_response_redacted_class_and_no_repeat(db):  # noqa: F811
    config = setup_binding(db)
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(
            200,
            json=envelope(
                {"knowledge_text": "模型检测到积液（E3）", "references": ["K5"]}
            ),
        )

    transport = httpx.MockTransport(handler)
    result = submit_v2(db["engine"], db["owner"], db["run"], config, transport)
    assert result["status"] == "invalid_response" and result["error_code"] in {
        "unsent_reference",
        "image_claim_forbidden",
    }
    assert (
        submit_v2(db["engine"], db["owner"], db["run"], config, transport)["sent"]
        is False
    )
    assert calls == [1]
    with db["engine"].connect() as conn:
        row = conn.execute(
            text(
                "SELECT knowledge_text,error_code FROM vision_v10_knowledge_attempts_v2"
            )
        ).one()
    assert row[0] is None and row[1] == result["error_code"]


def test_v2_concurrent_at_most_once(db):  # noqa: F811
    config = setup_binding(db)
    started, release = Event(), Event()
    calls = []

    def handler(request):
        calls.append(1)
        started.set()
        assert release.wait(5)
        return httpx.Response(
            200, json=envelope({"knowledge_text": "通用知识。", "references": ["K5"]})
        )

    transport = httpx.MockTransport(handler)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(
            submit_v2, db["engine"], db["owner"], db["run"], config, transport
        )
        assert started.wait(5)
        second = pool.submit(
            submit_v2, db["engine"], db["owner"], db["run"], config, transport
        ).result(timeout=5)
        release.set()
        assert first.result(timeout=5)["status"] == "pending_review"
    assert second == {"sent": False, "status": "inflight"} and len(calls) == 1


def test_legacy_pending_is_never_returned_by_ordinary_api(db):  # noqa: F811
    source = {"excerpt": "test"}
    with db["engine"].begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_v10_explanation_trials(case_id,run_id,owner_id,focus,knowledge_id,corpus_sha256,source_snapshot,result_origin,status,output_text) VALUES('V10-A04',:run,:owner,'E2','K2',:sha,CAST(:source AS jsonb),'trial_provider','pending_review',:body)"
            ),
            {
                "run": db["run"],
                "owner": db["owner"],
                "sha": "a" * 64,
                "source": json.dumps(source),
                "body": "模型检测到心影增大（E2）",
            },
        )
    with TestClient(
        create_app(Settings(db["url"]), run_check_worker=False),
        headers={"Origin": "http://127.0.0.1:15173"},
    ) as client:
        assert (
            client.post(
                "/api/auth/login",
                json={"username": db["names"][0], "password": db["password"]},
            ).status_code
            == 200
        )
        response = client.get(f"/api/research-runs/{db['run']}/v10-trial-explanations")
        assert response.status_code == 200
        row = response.json()["items"][0]
        assert row["status"] == "legacy_unapproved" and row["output_text"] is None
        assert "模型检测到" not in response.text


@pytest.mark.parametrize("mode", ["timeout", "limit"])
def test_v2_uncertain_and_provider_failure_never_repeat(db, mode):  # noqa: F811
    config = setup_binding(db)
    calls = []

    def handler(request):
        calls.append(1)
        if mode == "timeout":
            raise httpx.ReadTimeout("synthetic", request=request)
        return httpx.Response(429)

    transport = httpx.MockTransport(handler)
    first = submit_v2(db["engine"], db["owner"], db["run"], config, transport)
    assert first["status"] == ("unknown" if mode == "timeout" else "provider_error")
    again = submit_v2(db["engine"], db["owner"], db["run"], config, transport)
    assert (
        again["sent"] is False
        and again["status"] == first["status"]
        and len(calls) == 1
    )


@pytest.mark.parametrize("case", ["V10-A01", "V10-A04", "V10-A07", "V10-A10"])
def test_real_v2_window_rejects_other_cases(db, case):  # noqa: F811
    config = setup_binding(db, case)
    with pytest.raises(ContractError, match="case_not_authorized"):
        submit_v2(db["engine"], db["owner"], db["run"], config)
    with db["engine"].connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM vision_v10_knowledge_attempts_v2")
            ).scalar_one()
            == 0
        )


@pytest.mark.parametrize("case", ["V10-A04", "V10-A07", "V10-A10", "V10-A13"])
def test_selected_case_only_and_persistent_claim(db, case):  # noqa: F811
    config = setup_binding(db, case)
    config["case"] = case
    focus = {"V10-A04": "E2", "V10-A07": "E3", "V10-A10": "E4", "V10-A13": "E5"}[case]
    app = create_app(Settings(db["url"]), run_check_worker=False)
    app.state.v10_knowledge_operator_v2 = True
    app.state.v10_knowledge_case = case
    path = f"/api/research-runs/{db['run']}/v10-trial-explanations"
    with TestClient(app, headers={"Origin": "http://127.0.0.1:15173"}) as client:
        assert (
            client.post(
                "/api/auth/login",
                json={"username": db["names"][0], "password": db["password"]},
            ).status_code
            == 200
        )
        result = client.get(path).json()
        assert result["can_submit"] is True and result["submit_focus"] == focus
        app.state.v10_knowledge_case = "V10-A04" if case != "V10-A04" else "V10-A13"
        assert client.get(path).json()["can_submit"] is False
        with pytest.raises(ContractError, match="case_not_authorized"):
            submit_v2(
                db["engine"],
                db["owner"],
                db["run"],
                {**config, "case": app.state.v10_knowledge_case},
                httpx.MockTransport(lambda _: pytest.fail("must not send")),
            )
        app.state.v10_knowledge_case = case
        transport = httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json=envelope(
                    {"knowledge_text": "通用定义。", "references": ["K" + focus[1:]]}
                ),
            )
        )
        assert (
            submit_v2(db["engine"], db["owner"], db["run"], config, transport)["status"]
            == "pending_review"
        )
        assert client.get(path).json()["can_submit"] is False
        assert (
            submit_v2(db["engine"], db["owner"], db["run"], config, transport)["sent"]
            is False
        )


@pytest.mark.parametrize(
    "case", ["", "V10-A01", "V10-A04,V10-A07", "V10-A99", "v10-a04"]
)
def test_factory_rejects_missing_or_unapproved_case(monkeypatch, case):
    from medical_vision_api.v10_knowledge_operator_v2 import (
        create_knowledge_operator_v2,
    )

    monkeypatch.setenv("VISION_V10_KNOWLEDGE_CASE", case)
    with pytest.raises(ValueError, match="one approved synthetic case"):
        create_knowledge_operator_v2()


@pytest.mark.parametrize("case", ["V10-A04", "V10-A07", "V10-A10", "V10-A13"])
def test_factory_selects_one_authorized_case_without_network(monkeypatch, case):
    from types import SimpleNamespace

    from fastapi import FastAPI

    from medical_vision_api import v10_knowledge_operator_v2 as operator

    monkeypatch.setenv("VISION_V10_KNOWLEDGE_CASE", case)
    monkeypatch.setenv("VISION_V10_KNOWLEDGE_OPERATOR_V2", "1")
    monkeypatch.setenv("VISION_LOCAL_HTTP", "1")
    monkeypatch.setenv("VISION_TRUSTED_ORIGIN", "http://127.0.0.1:15173")
    for name in (
        "VISION_V03_TEST_IMAGE_HASHES",
        "VISION_V03_TEST_FAIL_STAGE",
        "VISION_V03_INTEGRATION_URL",
        "VISION_REVIEW_REAL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        operator,
        "Settings",
        SimpleNamespace(
            from_env=lambda: Settings(
                "postgresql+psycopg://vision_app:x@127.0.0.1:15570/vision_app"
            )
        ),
    )
    monkeypatch.setattr(operator, "create_app", lambda: FastAPI())
    app = operator.create_knowledge_operator_v2()
    assert app.state.v10_knowledge_case == case
