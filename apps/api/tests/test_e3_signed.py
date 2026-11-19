"""Regression checks for exact E3 readback and source-bound presentation."""

import hashlib
import uuid

import pytest

from medical_vision_api.e3_pilot_contract import (
    IsolatedPilot,
    WireError,
    signed_exchange,
    signed_payload,
)
from medical_vision_api.e3_pilot_transport import (
    CHAT,
    WORKSPACE,
    QueryKeys,
    SignedQuery,
    load_keys,
    request_bytes,
)

GENERATION = "d753dbd4-73db-4737-9b9e-94dab4bea547"
EXCERPT = "胸膜腔位于脏层胸膜与壁层胸膜之间。\n" + "原文说明。" * 160
DISPLAY = "原文记载「胸膜腔位于脏层胸膜与壁层胸膜之间」。"


@pytest.fixture
def exact(monkeypatch):
    owner, run, operation = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    keys = QueryKeys("fixture-query", b"s" * 32, b"p" * 32, frozenset({owner}))
    actor = keys.pseudonym("actor", str(owner))
    transport = keys.bind(actor, run, "machine:fixture")
    pilot = IsolatedPilot(WORKSPACE, {str(owner): actor}, frozenset({1}), transport)
    binding = {"message": "胸腔积液中的液体积在哪里？", "conversation_id": None,
               "parent_operation_id": None, "first_sources": []}
    source = {"document_id": 1, "chunk_index": 0, "filename": "fixture.pdf", "page_start": 1, "page_end": 1,
              "section_label": "示例", "source_generation": GENERATION, "source_revision": 2,
              "sha256": "b" * 64, "content": EXCERPT}
    reply = {"operation_id": str(operation), "workspace_key": WORKSPACE, "mode": "rag-chat",
             "request_sha256": hashlib.sha256(request_bytes(signed_payload(pilot, operation, binding))).hexdigest(),
             "vision_body_sha256": transport.body_digest, "state": "complete", "exact": True,
             "conversation_id": 10, "assistant_message_id": 12, "used_knowledge_base": True,
             "parent_operation_id": None, "display_response": DISPLAY, "citations": [source]}
    calls = []

    def request(self, method, path, actor, payload=None):
        calls.append((method, path, payload))
        if path == CHAT or path == f"/api/v1/chat-operations/{operation}":
            return 200, reply
        assert path == f"/api/v1/vision-e3/operations/{operation}/citations/verify"
        assert payload == {"document_id": 1, "chunk_index": 0, "assistant_message_id": 12}
        return 200, source

    monkeypatch.setattr(SignedQuery, "request", request)
    return pilot, actor, operation, binding, reply, calls


@pytest.mark.parametrize("length", [394, 953])
def test_exact_original_and_projection_are_independent(exact, length):
    pilot, actor, operation, binding, reply, calls = exact
    raw = "原" * length
    reply.update(response=raw, answer_sha256=hashlib.sha256(raw.encode()).hexdigest())
    first = signed_exchange(pilot, actor, operation, binding)
    assert first == signed_exchange(pilot, actor, operation, binding, recover=True)
    assert first["raw_response"] == raw and first["text"] == DISPLAY
    assert first["literature"][0]["excerpt_sha256"] == hashlib.sha256(EXCERPT.encode()).hexdigest()
    assert calls[0][0] == "POST" and calls[2] == ("GET", f"/api/v1/chat-operations/{operation}", None)


@pytest.mark.parametrize(("override", "code"), [
    ({"display_response": "篡" * 501}, "INVALID_RESPONSE"),
    ({"display_response": "其他轮次的正文"}, "EVIDENCE_CHANGED"),
    ({"answer_sha256": "0" * 64}, "INVALID_RESPONSE"),
    ({"vision_body_sha256": "0" * 64}, "INVALID_RESPONSE"),
    ({"request_sha256": "0" * 64}, "INVALID_RESPONSE"),
    ({"operation_id": str(uuid.uuid4())}, "INVALID_RESPONSE"),
    ({"parent_operation_id": str(uuid.uuid4())}, "INVALID_RESPONSE"),
])
def test_tampered_binding_and_projection_are_rejected(exact, override, code):
    pilot, actor, operation, binding, reply, _ = exact
    raw = "原回答"
    reply.update(response=raw, answer_sha256=hashlib.sha256(raw.encode()).hexdigest())
    reply.update(override)
    with pytest.raises(WireError, match=code):
        signed_exchange(pilot, actor, operation, binding, recover=True)


@pytest.mark.parametrize("state", ["running", "unknown", "complete"])
def test_non_exact_receipt_cannot_publish_text(exact, state):
    pilot, actor, operation, binding, reply, calls = exact
    reply.update(exact=False, state=state, response="unbound")
    assert signed_exchange(pilot, actor, operation, binding, recover=True) == {"upstream_status": state}
    assert len(calls) == 1


def test_private_port_and_pseudonyms(tmp_path):
    path = tmp_path / "query.json"
    owner = str(uuid.uuid4())
    path.write_text('{"query":"' + "x" * 32 + '","actor_signing":"' + "aa" * 32 + '","scope_secret":"'
                    + "bb" * 32 + '","owners":["' + owner + '"],"port":52765}')
    path.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        load_keys(path)
    path.chmod(0o600)
    keys = load_keys(path)
    assert keys.port == 52765
    actor = keys.pseudonym("actor", owner)
    run = keys.pseudonym("run", owner)
    assert actor not in (owner, run) and actor == keys.pseudonym("actor", owner)
    with pytest.raises(ValueError, match="destination"):
        keys.bind(actor, uuid.UUID(owner), "body").request("GET", "/api/v1/documents", actor)
