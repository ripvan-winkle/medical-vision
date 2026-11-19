import base64
import hashlib
import json
from datetime import UTC

import httpx
import pytest

from medical_vision_api import v19_grounded_service as service
from medical_vision_api.v19_grounded_contract import ContractError
from medical_vision_api.v19_private_diagnostics import LIMIT, capture


@pytest.mark.parametrize(
    "raw", [b"{bad json", b'{"choices":[{"message":{"content":"unsupported answer"}}]}']
)
def test_bounded_raw_is_exact_private_evidence(raw):
    d = capture(raw, "response_shape_invalid")
    assert base64.b64decode(d["raw_base64"]) == raw
    assert d["response_sha256"] == hashlib.sha256(raw).hexdigest()
    assert d["validation_code"] == "response_shape_invalid"


@pytest.mark.parametrize(
    "raw,key",
    [
        (b'{"api_key":"abc"}', None),
        (b'{"choices":[{"password":"x"}]}', None),
        (b"Bearer secret-value", None),
        (b"sk-supersecret123", None),
        (b"echo actual-secret", "actual-secret"),
        (b"password=hidden", None),
    ],
)
def test_secret_indicators_leave_only_hash_and_reason(raw, key):
    d = capture(raw, "response_json_invalid", api_key=key)
    assert d["raw_base64"] is None
    assert d["retention"] == "secret_indicator_rejected"
    assert raw.decode() not in json.dumps(d)


def test_oversize_and_untrusted_error_message():
    d = capture(b"x" * (LIMIT + 1), "secret user-supplied message")
    assert d["raw_base64"] is None and d["retention"] == "oversize_rejected"
    assert d["validation_code"] == "invalid_response"


@pytest.mark.parametrize(
    "raw,code",
    [(b"not json", "response_json_invalid"), (b"{}", "answer_references_invalid")],
)
def test_sender_carries_private_evidence_without_logging(
    monkeypatch, caplog, raw, code
):
    monkeypatch.setattr(service, "encoded", lambda _: b"{}")
    monkeypatch.setattr(service, "authorized_digest", lambda _: True)
    monkeypatch.setattr(
        service, "configuration", lambda: ("https://example.test", "test-private-key")
    )

    def reject(*args):
        raise ContractError("answer_references_invalid")

    monkeypatch.setattr(service, "validate_output", reject)
    with pytest.raises(service.GroundedError) as error:
        service.send(
            {},
            transport=httpx.MockTransport(lambda _: httpx.Response(200, content=raw)),
        )
    assert error.value.code == "invalid_response"
    assert error.value.diagnostic == code
    assert base64.b64decode(error.value.private_evidence["raw_base64"]) == raw
    assert "test-private-key" not in caplog.text
    assert raw.decode() not in caplog.text


def test_failed_evidence_is_private_and_cannot_be_approved(monkeypatch):
    import uuid
    from datetime import datetime
    from unittest.mock import MagicMock

    from medical_vision_api import grounded_followups as g

    raw = b'{"invalid":"untrusted private answer"}'
    evidence = capture(raw, "response_shape_invalid")

    def fail(*args, **kwargs):
        raise service.GroundedError(
            "invalid_response", 200, "response_shape_invalid", evidence
        )

    monkeypatch.setattr(g, "send", fail)
    engine = MagicMock()
    conn = engine.begin.return_value.__enter__.return_value
    attempt = uuid.uuid4()
    g.complete(engine, attempt, {}, recovery={"mock": "local"})
    calls = conn.execute.call_args_list
    assert len(calls) == 2
    assert "vision_grounded_private_diagnostics" in str(calls[0].args[0])
    assert calls[0].args[1]["kind"] == "recovery"
    assert "vision_grounded_recovery_deliveries" in str(calls[1].args[0])
    assert calls[1].args[1]["status"] == "failed"
    assert calls[1].args[1]["response"] is None
    row = {
        "id": attempt,
        "question": "q",
        "status": "failed",
        "error_code": "invalid_response:response_shape_invalid",
        "created_at": datetime.now(UTC),
        "response": raw.decode(),
        "source_snapshot": {},
    }
    view = g.view(row)
    assert "answer" not in view and "sources" not in view
    assert "untrusted private answer" not in json.dumps(view)


@pytest.mark.parametrize("nested", [False, True])
def test_unicode_escaped_actual_key_in_decoded_string_is_rejected(nested):
    key = "actualprivatecredential123"
    escaped = "".join(f"\\u{ord(c):04x}" for c in key)
    raw = ('{"choices":[{"message":{"content":"' + escaped + '"}}]}').encode()
    if nested:
        raw = json.dumps({"choices": [{"message": {"content": raw.decode()}}]}).encode()
    d = capture(raw, "duplicate_json_field", api_key=key)
    assert d["raw_base64"] is None
    assert d["validation_code"] == "duplicate_json_field"
    assert d["retention"] == "secret_indicator_rejected"


def test_inspection_depth_budget_and_invalid_unicode_fail_closed():
    value = "plain"
    for _ in range(15):
        value = json.dumps(value)
    assert capture(value.encode(), "response_json_invalid")["raw_base64"] is None
    assert capture(b"\xff", "response_json_invalid")["raw_base64"] is None


@pytest.mark.parametrize("nested", [False, True])
def test_duplicate_fields_never_hide_escaped_secret(nested):
    key = "privatecanarycredential123"
    escaped = "".join(f"\\u{ord(c):04x}" for c in key)
    raw = ('{"content":"' + escaped + '","content":"safe"}').encode()
    if nested:
        raw = json.dumps({"choices": [{"message": {"content": raw.decode()}}]}).encode()
    d = capture(raw, "response_shape_invalid", api_key=key)
    assert d["raw_base64"] is None
    assert d["retention"] == "duplicate_field_rejected"


def test_duplicate_safe_fields_also_metadata_only():
    assert (
        capture(b'{"x":1,"x":2}', "response_json_invalid")["retention"]
        == "duplicate_field_rejected"
    )
