import json

import httpx
import pytest
from sqlalchemy import text
from test_v10_bailian_offline import db  # noqa: F401

from medical_vision_api.run_contract import evidence_items
from medical_vision_api.v10_bailian_contract import SCORES, ContractError
from medical_vision_api.v10_trial_contract import case_data
from medical_vision_api.v10_trial_operator import submit_trial


@pytest.mark.parametrize("case", ["V10-A04", "V10-A07", "V10-A10", "V10-A13"])
def test_explicit_trial_ownership_and_duplicate(db, case):  # noqa: F811
    engine, owner, run = db["engine"], db["owner"], db["run"]
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_v10_trial_bindings(case_id,run_id,owner_id) VALUES (:case,:run,:owner)"
            ),
            {"run": run, "owner": owner, "case": case},
        )
    config = {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "key_file": str(db["config"].key_file),
    }
    calls = []

    def handler(request):
        payload = json.loads(json.loads(request.content)["messages"][1]["content"])
        calls.append(payload)
        assert payload == case_data(case, evidence_items(SCORES), True)
        output = {
            "text": "合成替身。",
            "references": [
                payload["evidence"][0]["reference"],
                payload["knowledge"][0]["reference"],
            ],
        }
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(output, ensure_ascii=False)},
                    }
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    with pytest.raises(ContractError, match="run_unavailable"):
        submit_trial(engine, db["other"], run, config, transport)
    result = submit_trial(engine, owner, run, config, transport)
    assert result["status"] == "pending_review" and result["sent"]
    assert submit_trial(engine, owner, run, config, transport)["sent"] is False
    assert len(calls) == 1
    with engine.connect() as conn:
        row = (
            conn.execute(
                text(
                    "SELECT output_text,source_snapshot FROM vision_v10_explanation_trials WHERE run_id=:run"
                ),
                {"run": run},
            )
            .mappings()
            .one()
        )
    assert row["output_text"] == "合成替身。"
    assert row["source_snapshot"]["excerpt"] == calls[0]["knowledge"][0]["excerpt"]


def test_concurrent_requests_claim_once(db):  # noqa: F811
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    engine, owner, run = db["engine"], db["owner"], db["run"]
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_v10_trial_bindings(case_id,run_id,owner_id) VALUES ('V10-A04',:run,:owner)"
            ),
            {"run": run, "owner": owner},
        )
    config = {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "key_file": str(db["config"].key_file),
    }
    started, release = Event(), Event()
    calls = []

    def handler(request):
        calls.append(1)
        started.set()
        assert release.wait(5)
        output = {"text": "合成替身。", "references": ["E2", "K2"]}
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(output, ensure_ascii=False)},
                    }
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(submit_trial, engine, owner, run, config, transport)
        assert started.wait(5)
        second = pool.submit(
            submit_trial, engine, owner, run, config, transport
        ).result(timeout=5)
        release.set()
        final = first.result(timeout=5)
    assert second == {"sent": False, "status": "inflight"}
    assert final["status"] == "pending_review" and len(calls) == 1


@pytest.mark.parametrize("kind", ["timeout", "limited"])
def test_error_is_recorded_without_resend(db, kind):  # noqa: F811
    engine, owner, run = db["engine"], db["owner"], db["run"]
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_v10_trial_bindings(case_id,run_id,owner_id) VALUES ('V10-A04',:run,:owner)"
            ),
            {"run": run, "owner": owner},
        )
    config = {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "key_file": str(db["config"].key_file),
    }
    calls = []

    def handler(request):
        calls.append(1)
        if kind == "timeout":
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        return httpx.Response(429)

    transport = httpx.MockTransport(handler)
    first = submit_trial(engine, owner, run, config, transport)
    expected = "unknown" if kind == "timeout" else "provider_error"
    assert first["status"] == expected
    assert submit_trial(engine, owner, run, config, transport) == {
        "sent": False,
        "status": expected,
    }
    assert len(calls) == 1
