import json
import uuid

import httpx
import pytest

from medical_vision_api.explainer import ExplainerConfig, ExplainerError
from medical_vision_api.research import ExplanationService, StageFailure, run_stage
from medical_vision_api.run_contract import evidence_items


@pytest.fixture
def inputs():
    items = evidence_items([0.123456789, None, 0.3, 0.4, 0.5])
    return {"prepare": {"synthetic": True}, "evidence": {"items": items}}


def service(handler, *, allowed=True):
    return ExplanationService(
        config=ExplainerConfig(
            "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
            "fake-model",
            "fake-key",
        ),
        transport=httpx.MockTransport(handler),
        authorized=allowed,
        source="test_transport",
    )


def test_injected_mock_adapter_receives_only_minimum_evidence(inputs):
    requests = []

    def handler(request):
        requests.append(request)
        payload = json.loads(json.loads(request.content)["messages"][1]["content"])
        assert all(
            set(x) == {"reference", "label", "score"} for x in payload["evidence"]
        )
        result = {"items": [{**x, "text": "合成解释"} for x in payload["evidence"]]}
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(result, ensure_ascii=False)},
                    }
                ]
            },
        )

    result = run_stage("explanation", {}, inputs, explanation_service=service(handler))
    assert len(requests) == 1
    assert (
        result["source"] == "test_transport"
        and result["provider"] == "aliyun-bailian-beijing"
    )
    assert result["model"] == "fake-model" and result["prompt_version"]
    assert result["items"][1]["score"] is None


@pytest.mark.parametrize("failure", ["status", "timeout"])
def test_injected_errors_fail_without_leaking_details(inputs, failure):
    def handler(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("sensitive data")
        return httpx.Response(503, text="sensitive data")

    with pytest.raises(
        StageFailure,
        match="explanation_timeout"
        if failure == "timeout"
        else "explanation_unavailable",
    ) as error:
        run_stage("explanation", {}, inputs, explanation_service=service(handler))
    assert "sensitive" not in str(error.value)


def test_unapproved_capability_never_calls_transport(inputs):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200)

    with pytest.raises(StageFailure):
        run_stage(
            "explanation",
            {},
            inputs,
            explanation_service=service(handler, allowed=False),
        )
    assert requests == []


def test_source_cannot_mislabel_replay_or_mock_as_external():
    config = ExplainerConfig(
        "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "fake-model",
        "fake-key",
    )
    transport = httpx.MockTransport(lambda request: httpx.Response(200))
    with pytest.raises(ValueError):
        ExplanationService(
            config=config, authorized=True, transport=transport, source="external"
        )
    with pytest.raises(ValueError):
        ExplanationService(
            config=config, authorized=True, transport=transport, source="replay"
        )
    with pytest.raises(ValueError):
        ExplanationService(config=config, authorized=True, source="test_transport")
    assert "fake-key" not in repr(config)


def test_external_permit_is_consumed_once_even_on_failure(inputs, monkeypatch):
    from medical_vision_api import research

    calls = []

    def fake(*args, **kwargs):
        calls.append("attempt")
        raise ExplainerError("request_or_response_error")

    monkeypatch.setattr(research, "explain", fake)
    run_id = uuid.uuid4()
    permit = research.OneShotExternalPermit(
        run_id, research.evidence_fingerprint(inputs["evidence"]["items"])
    )
    config = ExplainerConfig(
        "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "fake-model",
        "fake-key",
    )
    adapter = ExplanationService(
        config=config, authorized=True, source="external", permit=permit
    )
    with pytest.raises(StageFailure):
        run_stage("explanation", {}, inputs, explanation_service=adapter, run_id=run_id)
    with pytest.raises(StageFailure):
        run_stage("explanation", {}, inputs, explanation_service=adapter, run_id=run_id)
    assert calls == ["attempt"]


def test_one_shot_permit_is_thread_safe():
    import concurrent.futures

    from medical_vision_api.research import OneShotExternalPermit, evidence_fingerprint

    run_id = uuid.uuid4()
    items = evidence_items([0.1] * 5)
    permit = OneShotExternalPermit(run_id, evidence_fingerprint(items))
    assert not permit.consume(uuid.uuid4(), items)
    assert not permit.consume(run_id, evidence_items([0.2] * 5))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: permit.consume(run_id, items), range(16)))
    assert results.count(True) == 1


def test_content_failure_is_sanitized_and_classified_in_stage(inputs):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"finish_reason": "stop", "message": {"content": '{"items":[]}'}}
                ]
            },
        )

    with pytest.raises(StageFailure, match="explanation_items_count") as error:
        run_stage("explanation", {}, inputs, explanation_service=service(handler))
    assert "{" not in str(error.value)


def test_test_transport_retains_existing_engineering_check_for_mismatch(inputs):
    from medical_vision_api.run_contract import check_explanations

    def handler(request):
        items = json.loads(json.loads(request.content)["messages"][1]["content"])[
            "evidence"
        ]
        output = [{**item, "text": "合成解释"} for item in items]
        output[0]["label"] = "模拟冲突"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps({"items": output}, ensure_ascii=False)
                        },
                    }
                ]
            },
        )

    result = run_stage("explanation", {}, inputs, explanation_service=service(handler))
    issues = check_explanations(inputs["evidence"]["items"], result["items"])
    assert any(x["code"] == "label_mismatch" and x["reference"] == "E1" for x in issues)


def test_external_text_rejection_preserves_evidence_and_allows_new_permit(
    inputs, monkeypatch
):
    from medical_vision_api import research
    from medical_vision_api.explainer import (
        SCORE_MISSING_TEXT,
        SCORE_PRESENT_TEXT,
        explain,
    )

    original = json.loads(json.dumps(inputs, ensure_ascii=False))
    mode = {"unsafe": True}

    def mock(request):
        items = json.loads(json.loads(request.content)["messages"][1]["content"])[
            "evidence"
        ]
        for item in items:
            item["text"] = (
                SCORE_MISSING_TEXT if item["score"] is None else SCORE_PRESENT_TEXT
            )
        if mode["unsafe"]:
            items[0]["text"] = "证据显示存在肺不张迹象"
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

    def replay(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(mock)
        return explain(*args, **kwargs)

    monkeypatch.setattr(research, "explain", replay)
    run_id = uuid.uuid4()
    config = ExplainerConfig(
        "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "qwen3.8-flash",
        "fake",
    )

    def external():
        return ExplanationService(
            config,
            authorized=True,
            source="external",
            permit=research.OneShotExternalPermit(
                run_id, research.evidence_fingerprint(inputs["evidence"]["items"])
            ),
        )

    with pytest.raises(StageFailure, match="^explanation_content_unsafe$"):
        run_stage(
            "explanation", {}, inputs, explanation_service=external(), run_id=run_id
        )
    assert inputs == original
    mode["unsafe"] = False
    recovered = run_stage(
        "explanation", {}, inputs, explanation_service=external(), run_id=run_id
    )
    assert recovered["items"][1]["score"] is None
    assert recovered["items"][0]["text"] == SCORE_PRESENT_TEXT
    assert inputs == original
