"""Provider adapter checks: explicit MockTransport only; never real HTTP."""

import copy
import hashlib
import json
import os
from pathlib import Path

import httpx
import pytest
from v19_fixtures import synthetic_payload

from medical_vision_api import v19_grounded_contract as contract
from medical_vision_api import v19_grounded_service as service
from medical_vision_api.cv_contract import MODEL_VERSION
from medical_vision_api.run_contract import evidence_items
from medical_vision_api.sample_learning import for_registered_sample
from medical_vision_api.sample_provenance import REGISTERED_SAMPLE_HASHES

ENDPOINT = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
FAKE_KEY = "synthetic-test-key-not-a-real-credential"


@pytest.fixture
def payload():
    sample = for_registered_sample("sample-1", *REGISTERED_SAMPLE_HASHES["sample-1"])
    return contract.build_payload(
        contract.CASES["V19-N01"]["question"],
        evidence_items([0.1, 0.2, None, 0.6576030254364014, 0.5]),
        sample,
        model_version=MODEL_VERSION,
    )


def response_body():
    return {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps(
                        {
                            "answer": "E4 是未校准模型输出，不是患病概率或诊断；请对照 S1 原标注。",
                            "references": ["E4", "S1"],
                            "next_step": {"action": "open_evidence", "reference": "E4"},
                        },
                        ensure_ascii=False,
                    )
                },
            }
        ]
    }


def mock_access(monkeypatch, authorized=True):
    monkeypatch.setattr(service, "configuration", lambda: (ENDPOINT, FAKE_KEY))
    monkeypatch.setattr(service, "authorized_digest", lambda value: authorized)


def private_file(tmp_path, name, value):
    path = tmp_path / name
    path.write_text(json.dumps(value), encoding="utf-8")
    path.chmod(0o600)
    return path


def manifest(tmp_path, monkeypatch, allowed):
    path = private_file(
        tmp_path,
        "manifest.json",
        {
            "contract": contract.VERSION,
            "batch_id": "11111111-1111-4111-8111-111111111111",
            "source_rejected_delivery_id": "22222222-2222-4222-8222-222222222222",
            "source_response_digest": "a" * 64,
            "source_v2_attempt_id": "55555555-5555-4555-8555-555555555555",
            "source_v2_response_digest": "c" * 64,
            "source_v3_attempt_id": "66666666-6666-4666-8666-666666666666",
            "source_v3_response_digest": "d" * 64,
            "requests": [
                {
                    "request_digest": d,
                    "owner_id": "33333333-3333-4333-8333-333333333333",
                    "run_id": "44444444-4444-4444-8444-444444444444",
                    "body_key": "key",
                    "case": "V19-N01",
                    "purpose": "minimal_evidence_routing_correction",
                    "payload_digest": "b" * 64,
                }
                for d in allowed
            ]
            if isinstance(allowed, list)
            else allowed,
        },
    )
    monkeypatch.setenv("VISION_V19_ENABLE_REAL", "1")
    monkeypatch.setenv("VISION_V19_APPROVED_MANIFEST", str(path))
    return path


def config_file(
    tmp_path, monkeypatch, *, endpoint=None, model="qwen3.8-flash", key=FAKE_KEY
):
    path = tmp_path / "provider.env"
    path.write_text(
        "# Synthetic configuration for offline tests\n"
        f"export VISION_EXPLAINER_BASE_URL='{endpoint or ENDPOINT.removesuffix('/chat/completions')}'\n"
        f"VISION_EXPLAINER_MODEL={model}\n"
        f"VISION_EXPLAINER_API_KEY='{key}'\n",
        encoding="utf-8",
    )
    path.chmod(0o600)
    monkeypatch.setenv("VISION_V19_CONFIG_FILE", str(path))
    return path


def test_encoding_digest_and_request_match_approved_payload(payload):
    before = copy.deepcopy(payload)
    raw = service.encoded(payload)
    assert isinstance(raw, bytes)
    contract.verify_body(raw, payload)
    assert json.loads(raw) == contract.build_body(payload)
    assert service.request_digest(payload) == hashlib.sha256(raw).hexdigest()
    assert payload == before
    assert FAKE_KEY.encode() not in raw


def test_changed_payload_fails_before_configuration_or_http(monkeypatch, payload):
    bad = copy.deepcopy(payload)
    bad["private_note"] = "do not send"
    monkeypatch.setattr(
        service, "configuration", lambda: pytest.fail("configuration reached")
    )
    with pytest.raises(contract.ContractError):
        service.send(
            bad,
            transport=httpx.MockTransport(lambda request: pytest.fail("HTTP reached")),
        )


def test_manifest_private_file_exact_digest_and_enable_gate(
    tmp_path, monkeypatch, payload
):
    digest = service.request_digest(payload)
    path = manifest(tmp_path, monkeypatch, [digest])
    assert service.private_json(path)["requests"][0]["request_digest"] == digest
    assert service.authorized_digest(digest)
    assert not service.authorized_digest("0" * 64)
    assert not service.authorized_digest(digest[:-1])
    monkeypatch.setenv("VISION_V19_ENABLE_REAL", "0")
    assert not service.authorized_digest(digest)
    monkeypatch.delenv("VISION_V19_ENABLE_REAL")
    assert not service.authorized_digest(digest)


@pytest.mark.parametrize("mode", [0o644, 0o640, 0o604])
def test_manifest_requires_private_mode(tmp_path, monkeypatch, payload, mode):
    digest = service.request_digest(payload)
    path = manifest(tmp_path, monkeypatch, [digest])
    path.chmod(mode)
    assert not service.authorized_digest(digest)


def test_manifest_rejects_symlink_missing_bad_contract_and_bad_json(
    tmp_path, monkeypatch, payload
):
    digest = service.request_digest(payload)
    path = manifest(tmp_path, monkeypatch, [digest])
    link = tmp_path / "link.json"
    link.symlink_to(path)
    monkeypatch.setenv("VISION_V19_APPROVED_MANIFEST", str(link))
    assert not service.authorized_digest(digest)
    monkeypatch.setenv("VISION_V19_APPROVED_MANIFEST", str(tmp_path / "absent.json"))
    assert not service.authorized_digest(digest)
    monkeypatch.setenv("VISION_V19_APPROVED_MANIFEST", str(path))
    path.write_text('{"contract":"other","allowed_request_digests":["' + digest + '"]}')
    assert not service.authorized_digest(digest)
    path.write_text("not json")
    assert not service.authorized_digest(digest)


def test_manifest_rejects_relative_and_other_owner(tmp_path, monkeypatch):
    path = private_file(tmp_path, "test.json", {})
    with pytest.raises(ValueError):
        service.private_json(Path("relative.json"))
    monkeypatch.setattr(service.os, "getuid", lambda: os.stat(path).st_uid + 1)
    with pytest.raises(ValueError):
        service.private_json(path)


@pytest.mark.parametrize("kind", ["string", "dict", "none", "integer"])
def test_manifest_requires_list_allowlist(tmp_path, monkeypatch, kind):
    value = "0" * 64
    allowed = {
        "string": "prefix" + value + "suffix",
        "dict": {value: True},
        "none": None,
        "integer": 123,
    }[kind]
    manifest(tmp_path, monkeypatch, allowed)
    # Non-list representations cannot become substring or dictionary-key grants.
    assert service.authorized_digest(value) is False


def test_manifest_non_object_is_fail_closed(tmp_path, monkeypatch):
    path = private_file(tmp_path, "manifest.json", [])
    monkeypatch.setenv("VISION_V19_ENABLE_REAL", "1")
    monkeypatch.setenv("VISION_V19_APPROVED_MANIFEST", str(path))
    assert service.authorized_digest("0" * 64) is False


def test_private_config_reads_only_expected_fields(tmp_path, monkeypatch):
    config_file(tmp_path, monkeypatch)
    assert service.configuration() == (ENDPOINT, FAKE_KEY)


@pytest.mark.parametrize(
    "change", ["permissions", "symlink", "missing", "model", "empty_key", "bad_quotes"]
)
def test_invalid_config_is_sanitized_before_http(
    tmp_path, monkeypatch, payload, change
):
    path = config_file(tmp_path, monkeypatch)
    monkeypatch.setattr(service, "authorized_digest", lambda value: True)
    if change == "permissions":
        path.chmod(0o644)
    if change == "symlink":
        link = tmp_path / "link.env"
        link.symlink_to(path)
        monkeypatch.setenv("VISION_V19_CONFIG_FILE", str(link))
    if change == "missing":
        path.unlink()
    if change == "model":
        path.write_text(path.read_text().replace("qwen3.8-flash", "wrong-model"))
    if change == "empty_key":
        path.write_text(path.read_text().replace(FAKE_KEY, ""))
    if change == "bad_quotes":
        path.write_text("VISION_EXPLAINER_API_KEY='unterminated")
    with pytest.raises(service.GroundedError) as exc:
        service.send(
            payload,
            transport=httpx.MockTransport(lambda request: pytest.fail("HTTP reached")),
        )
    assert exc.value.code == "not_configured"
    assert FAKE_KEY not in str(exc.value)


@pytest.mark.parametrize(
    "url",
    [
        "http://dashscope.aliyuncs.com/compatible-mode/v1",
        "https://evil.test/compatible-mode/v1",
        "https://dashscope.aliyuncs.com/compatible-mode/v1?secret=x",
    ],
)
def test_unapproved_endpoint_is_sanitized_before_http(
    tmp_path, monkeypatch, payload, url
):
    config_file(tmp_path, monkeypatch, endpoint=url)
    monkeypatch.setattr(service, "authorized_digest", lambda value: True)
    with pytest.raises(service.GroundedError) as exc:
        service.send(
            payload,
            transport=httpx.MockTransport(lambda request: pytest.fail("HTTP reached")),
        )
    assert exc.value.code == "not_configured"


def test_missing_authorization_stops_before_configuration_and_http(
    monkeypatch, payload
):
    monkeypatch.setattr(service, "authorized_digest", lambda value: False)
    monkeypatch.setattr(
        service, "configuration", lambda: pytest.fail("configuration reached")
    )
    with pytest.raises(service.GroundedError) as exc:
        service.send(
            payload,
            transport=httpx.MockTransport(lambda request: pytest.fail("HTTP reached")),
        )
    assert exc.value.code == "not_authorized"


def test_mock_success_exact_request_body_and_auth_header(monkeypatch, payload):
    mock_access(monkeypatch)
    seen = []

    def handler(request):
        seen.append(request)
        assert str(request.url) == ENDPOINT
        assert request.method == "POST"
        assert request.headers["Authorization"] == "Bearer " + FAKE_KEY
        assert request.headers["Content-Type"] == "application/json"
        assert request.content == service.encoded(payload)
        assert FAKE_KEY.encode() not in request.content
        assert request.extensions["timeout"] == {
            "connect": 30,
            "read": 30,
            "write": 30,
            "pool": 30,
        }
        return httpx.Response(200, json=response_body())

    answer, status = service.send(payload, transport=httpx.MockTransport(handler))
    assert status == 200 and answer["references"] == ["E4", "S1"]
    assert len(seen) == 1


@pytest.mark.parametrize(
    "exception", [httpx.ReadTimeout, httpx.ConnectTimeout, httpx.ConnectError]
)
def test_transport_failure_is_unknown_and_not_retried(monkeypatch, payload, exception):
    mock_access(monkeypatch)
    count = 0

    def handler(request):
        nonlocal count
        count += 1
        raise exception("sensitive provider detail", request=request)

    with pytest.raises(service.GroundedError) as exc:
        service.send(payload, transport=httpx.MockTransport(handler))
    assert exc.value.code == "unknown"
    assert count == 1
    assert "sensitive" not in str(exc.value)


@pytest.mark.parametrize("status", [400, 401, 429, 500, 503])
def test_non_200_is_provider_error_without_response_leak(monkeypatch, payload, status):
    mock_access(monkeypatch)
    with pytest.raises(service.GroundedError) as exc:
        service.send(
            payload,
            transport=httpx.MockTransport(
                lambda request: httpx.Response(status, text="private provider detail")
            ),
        )
    assert exc.value.code == "provider_error" and exc.value.status == status
    assert "private" not in str(exc.value)


def test_redirect_is_not_followed(monkeypatch, payload):
    mock_access(monkeypatch)
    requests = []

    def handler(request):
        requests.append(str(request.url))
        return httpx.Response(307, headers={"Location": "https://evil.test/steal"})

    with pytest.raises(service.GroundedError) as exc:
        service.send(payload, transport=httpx.MockTransport(handler))
    assert exc.value.code == "provider_error" and exc.value.status == 307
    assert requests == [ENDPOINT]


@pytest.mark.parametrize(
    "mode", ["bad_json", "wrong_shape", "extra_ref", "clinical_claim", "incomplete"]
)
def test_invalid_output_is_sanitized(monkeypatch, payload, mode):
    mock_access(monkeypatch)
    body = response_body()
    if mode == "wrong_shape":
        body = {"unexpected": True}
    if mode == "extra_ref":
        body["choices"][0]["message"]["content"] = json.dumps(
            {"answer": "E99", "references": ["E99"]}
        )
    if mode == "clinical_claim":
        body["choices"][0]["message"]["content"] = json.dumps(
            {"answer": "本图显示气胸", "references": ["E4"]}
        )
    if mode == "incomplete":
        body["choices"][0]["finish_reason"] = "length"
    response = (
        httpx.Response(200, content=b"not-json")
        if mode == "bad_json"
        else httpx.Response(200, json=body)
    )
    with pytest.raises(service.GroundedError) as exc:
        service.send(payload, transport=httpx.MockTransport(lambda request: response))
    assert exc.value.code == "invalid_response" and exc.value.status == 200


@pytest.mark.parametrize("mode", ["success", "content_failure", "secret"])
def test_source_clarification_ordinary_safe_audit_before_content_gate(
    monkeypatch, mode
):
    source = synthetic_payload("V19-N02", source_clarification=True)
    mock_access(monkeypatch)
    envelope = response_body()
    answer = json.loads(envelope["choices"][0]["message"]["content"])
    if mode == "content_failure":
        answer["references"] = ["E999"]
    if mode == "secret":
        answer["answer"] = FAKE_KEY
    envelope["choices"][0]["message"]["content"] = json.dumps(answer)
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=envelope))
    if mode == "success":
        result, status, evidence = service.send(source, transport=transport)
        assert status == 200 and result["text"] == answer["answer"]
        assert evidence["response"] == answer and evidence["publishable"] is False
    else:
        with pytest.raises(service.GroundedError) as caught:
            service.send(source, transport=transport)
        evidence = caught.value.private_evidence
        assert caught.value.code == "invalid_response"
        if mode == "content_failure":
            assert (
                evidence["response"] == answer
                and evidence["status"] == "safe_rejected_review_only"
            )
        else:
            assert "response" not in evidence and FAKE_KEY not in json.dumps(evidence)


def test_ordinary_complete_keeps_success_audit_private_pending(monkeypatch):
    import uuid
    from datetime import datetime
    from unittest.mock import MagicMock

    from medical_vision_api import grounded_followups as g

    response = {
        "text": "待独立审查的安全实际回答",
        "references": ["E4"],
        "next_step": {"action": "open_evidence", "reference": "E4"},
    }
    evidence = {"response": {"answer": response["text"]}, "publishable": False}
    monkeypatch.setattr(g, "send", lambda payload: (response, 200, evidence))
    engine = MagicMock()
    conn = engine.begin.return_value.__enter__.return_value
    attempt = uuid.uuid4()
    g.complete(engine, attempt, {})
    calls = conn.execute.call_args_list
    assert len(calls) == 2 and "vision_grounded_private_diagnostics" in str(
        calls[0].args[0]
    )
    assert calls[0].args[1]["kind"] == "ordinary"
    assert calls[1].args[1]["status"] == "pending_review"
    row = {
        "id": attempt,
        "question": "q",
        "status": "pending_review",
        "error_code": None,
        "created_at": datetime.now(),
        "finished_at": None,
        "response": response,
        "source_snapshot": {},
        "provider_http": 200,
    }
    viewed = g.view(row)
    assert (
        "answer" not in viewed
        and "sources" not in viewed
        and "diagnostic" not in viewed
    )
