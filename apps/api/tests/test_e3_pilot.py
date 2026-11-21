"""E3 wire, ownership and receipt checks using synthetic local services."""

import uuid

import pytest
import test_followups
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_followups import ORIGIN, ROOT, ctx  # noqa: F401

from medical_vision_api import research
from medical_vision_api.e3_pilot_contract import IsolatedPilot
from medical_vision_api.followups import context
from medical_vision_api.main import create_app
from medical_vision_api.sample_provenance import REGISTERED_SAMPLE_HASHES

SCORE = 0.6880325675010681
WORKSPACE = "isolated-chest-fixture"
RAG = "/api/v1/rag-chat"
VERIFY = "/api/v1/conversations/17/citations/verify"
LOCATORS = [{"document_id": 11, "chunk_index": 4}, {"document_id": 22, "chunk_index": 7}]
EXCERPTS = {
    11: "合成术语表。积液位于胸膜腔内。",
    22: "合成解剖笔记。脏层与壁层胸膜之间的潜在间隙称为胸膜腔。",
}


class NativeFixture:
    def __init__(self):
        self.calls = []
        self.revoked = False
        self.chat_variant = "hit"
        self.citation_variant = "valid"
        self.receipt_state = "running"
        self.receipt_overrides = {}

    def allowed(self, *, workspace_key, actor):
        return not self.revoked and workspace_key == WORKSPACE and actor in ("actor-a", "actor-b")

    def request(self, method, path, actor, payload=None):
        self.calls.append((method, path, actor, payload))
        if path == RAG:
            assert method == "POST"
            if self.chat_variant == "timeout":
                raise TimeoutError
            if self.chat_variant == "not-found":
                return 404, {"detail": {"code": "NO_MATCH"}}
            return 200, {
                "conversation_id": 17, "workspace_key": WORKSPACE,
                "used_knowledge_base": self.chat_variant != "no-knowledge",
                "response": "液体积在脏层和壁层胸膜之间的胸膜腔。", "citations": (
                    [{"document_id": 33, "chunk_index": 2}] if "conversation_id" in payload else LOCATORS
                ),
            }
        if path == VERIFY:
            assert method == "POST" and payload in LOCATORS
            if self.citation_variant == "revoked":
                return 403, {"detail": {"code": "ACCESS_CHANGED"}}
            if self.citation_variant == "changed":
                return 409, {"detail": {"code": "EVIDENCE_CHANGED"}}
            doc = payload["document_id"]
            page = doc + (1 if self.citation_variant == "moved" else 0)
            return 200, {
                **payload, "filename": f"fixture-{doc}.txt", "page_start": page, "page_end": page,
                "section_label": f"合成段落 {doc}", "content": EXCERPTS[doc],
            }
        assert method == "GET" and path.startswith("/api/v1/chat-operations/")
        return 200, {
            "operation_id": path.rsplit("/", 1)[1], "state": self.receipt_state,
            "conversation_id": 17, "workspace_key": WORKSPACE, "mode": "rag-chat",
            "message": "固定问题之外的多余字段", "result": {"response": "未与原操作精确绑定的正文"},
            **self.receipt_overrides,
        }


@pytest.fixture(autouse=True)
def pinned_score(monkeypatch):
    scores = list(test_followups.SCORES)
    scores[2] = SCORE
    monkeypatch.setattr(test_followups, "SCORES", scores)


@pytest.fixture
def isolated(ctx, monkeypatch):  # noqa: F811
    engine = ctx["engine"]
    second = uuid.UUID(ctx["runs"][1])
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(ROOT / "data/samples/approved/manifest.json"))
    sample_hash = REGISTERED_SAMPLE_HASHES["sample-2"][1]
    original_is_test_input = research.is_test_input
    monkeypatch.setattr(research, "is_test_input", lambda row: (
        (row["source_kind"], row["input_sha256"]) == ("sample", sample_hash) or original_is_test_input(row)
    ))

    def sample_run(client):
        staged = client.post("/api/image-inputs", data={"sample_id": "sample-2"})
        assert staged.status_code == 200, staged.text
        confirmation = client.post(f"/api/image-inputs/{staged.json()['id']}/confirm", json={"confirmed": True})
        assert confirmation.status_code == 200, confirmation.text
        started = client.post(f"/api/image-records/{confirmation.json()['id']}/run")
        assert started.status_code == 200, started.text
        run = started.json()["id"]
        assert client.get(f"/api/research-runs/{run}").json()["status"] == "succeeded"
        return uuid.UUID(run)

    first, other = (sample_run(ctx[client]) for client in ("a", "b"))
    with engine.begin() as conn:
        owners = {
            run: conn.execute(text("SELECT owner_id FROM vision_research_runs WHERE id=:run"),
                              {"run": run}).scalar_one()
            for run in (first, second, other)
        }
        scopes = {run: context(conn, run, owners[run], "machine") for run in owners}
        keys = {run: scope["key"] for run, scope in scopes.items()}
        for run in (first, other):
            source = scopes[run]["source_snapshot"]
            assert source["source_kind"] == "sample"
            assert source["input_sha256"] == sample_hash
    fixture = NativeFixture()
    app = create_app(test_followups.Settings(engine.url.render_as_string(hide_password=False)), run_check_worker=False, e3_pilot=IsolatedPilot(
        WORKSPACE, {str(owners[first]): "actor-a", str(owners[other]): "actor-b"},
        frozenset({11, 22, 33}), fixture,
    ))
    assert ctx["a"].post(f"/api/research-runs/{first}/e3-pilot").status_code == 404
    with TestClient(app, headers=ORIGIN) as a, TestClient(app, headers=ORIGIN) as b:
        a.cookies.update(ctx["a"].cookies)
        b.cookies.update(ctx["b"].cookies)
        yield a, b, first, second, other, keys, fixture


def send(client, run, key, op, parent=None):
    data = {"base": "machine", "body_key": key, "intent": "definition"}
    if parent is not None:
        data.update(intent="source", parent_operation_id=str(parent))
    return client.post(f"/api/research-runs/{run}/e3-pilot", json=data, headers={"Idempotency-Key": str(op)})


def test_record_timeline_merges_an_older_run_without_reusing_its_knowledge(isolated):
    a, b, old_run, _, _, keys, fixture = isolated
    operation = uuid.uuid4()
    original = send(a, old_run, keys[old_run], operation).json()
    record = original["record_id"]
    started = a.post(f"/api/image-records/{record}/runs",
                     json={"expected_run_id": str(old_run)},
                     headers={"Idempotency-Key": str(uuid.uuid4())})
    assert started.status_code == 200, started.text
    run = started.json()["id"]
    root = f"/api/research-runs/{run}"
    assert a.get(root).json()["status"] == "succeeded"
    submitted = a.post(root + "/followups", json={"base": "machine", "question": "E4 的分数是什么？"},
                       headers={"Idempotency-Key": str(uuid.uuid4())})
    assert submitted.status_code == 202
    timeline = root + "/record-followups"
    assert b.get(timeline).status_code == 404
    turns = a.get(timeline).json()["items"]
    assert [(row["source"], row["run_id"]) for row in turns] == [("local", run), ("e3", str(old_run))]
    assert turns[0]["answer"]["references"] == ["E4"]
    fixed = turns[1]["e3"]
    assert fixed["answer"]["text"] == original["answer"]["text"]
    cite = fixed["answer"]["literature"][0]
    url = f"/api/research-runs/{old_run}/e3-pilot/{operation}/sources/{cite['id']}"
    assert a.get(url).json()["excerpt"] == EXCERPTS[cite["document_id"]]
    fixture.revoked = True
    assert a.get(url).status_code == 403
    revoked = a.get(timeline).json()["items"][1]["e3"]
    assert revoked["error_code"] == "ACCESS_CHANGED"
    assert revoked["answer"]["text"] is None and revoked["answer"]["literature"] == []
    assert "historical_literature" not in revoked
    assert len([call for call in fixture.calls if call[1] == RAG]) == 1


@pytest.mark.parametrize("variant", ["hit", "not-found", "no-knowledge"])
def test_continuation_reopens_each_first_turn_source(isolated, variant):
    a, _, run, _, _, keys, fixture = isolated
    first, follow = uuid.uuid4(), uuid.uuid4()
    response = send(a, run, keys[run], first)
    assert response.status_code == 202, response.text
    original = response.json()
    fixture.chat_variant = variant
    response = send(a, run, keys[run], follow, first)
    assert response.status_code == 202, response.text
    second = response.json()
    assert original["status"] == second["status"] == "completed"
    assert original["conversation_id"] == second["conversation_id"] == 17
    assert second["answer"]["evidence"][0]["score"] == SCORE
    assert second["answer"]["evidence"][0]["run_id"] == str(run)
    assert second["answer"]["literature"] == original["answer"]["literature"]
    assert [entry[3] for entry in fixture.calls if entry[1] == VERIFY] == LOCATORS * 2
    assert [entry[3] for entry in fixture.calls if entry[1] == RAG] == [
        {"operation_id": str(first), "workspace_key": WORKSPACE, "message": "胸腔积液中的液体积在哪里？"},
        {"operation_id": str(follow), "workspace_key": WORKSPACE, "message": "上轮定义出自哪一段？", "conversation_id": 17},
    ]
    url = f"/api/research-runs/{run}/e3-pilot/{follow}"
    for citation in second["answer"]["literature"]:
        source = a.get(f"{url}/sources/{citation['id']}")
        assert source.status_code == 200
        assert source.json()["citation"] == citation
        assert source.json()["excerpt"] == EXCERPTS[citation["document_id"]]
    assert send(a, run, keys[run], follow, first).json() == second
    assert len([entry for entry in fixture.calls if entry[1] == RAG]) == 2


@pytest.mark.parametrize(("variant", "code", "http_status"), [
    ("revoked", "ACCESS_CHANGED", 403), ("changed", "EVIDENCE_CHANGED", 409), ("moved", "EVIDENCE_CHANGED", 409),
])
def test_continuation_withdraws_stale_sources_even_without_new_hit(isolated, variant, code, http_status):
    a, _, run, _, _, keys, fixture = isolated
    first, follow = uuid.uuid4(), uuid.uuid4()
    initial = send(a, run, keys[run], first).json()
    assert initial["status"] == "completed"
    fixture.chat_variant = "not-found"
    fixture.citation_variant = variant
    second = send(a, run, keys[run], follow, first).json()
    assert (second["status"], second["error_code"]) == ("failed", code)
    assert "answer" not in second
    url = f"/api/research-runs/{run}/e3-pilot/{first}"
    history = a.get(url).json()
    assert history["answer"]["text"] is None and history["answer"]["literature"] == []
    assert history["historical_literature"] == initial["answer"]["literature"]
    assert a.get(f"{url}/sources/11:4").status_code == http_status


@pytest.mark.parametrize("continuation", [False, True])
def test_native_receipt_keeps_exact_operation_and_status(isolated, continuation):
    a, b, run, other_image, other_owner_run, keys, fixture = isolated
    root = f"/api/research-runs/{run}/e3-pilot"
    first, pending = uuid.uuid4(), uuid.uuid4()
    parent = None
    if continuation:
        assert send(a, run, keys[run], first).json()["status"] == "completed"
        parent = first
    fixture.chat_variant = "timeout"
    response = send(a, run, keys[run], pending, parent).json()
    assert response["status"] == "awaiting_receipt"
    assert send(a, run, keys[run], pending, parent).json() == response
    assert b.get(f"{root}/{pending}").status_code == 404
    assert a.get(f"/api/research-runs/{other_image}/e3-pilot/{pending}").status_code == 404
    assert send(b, other_owner_run, keys[other_owner_run], uuid.uuid4(), pending).status_code == 404
    for state in ("running", "complete"):
        fixture.receipt_state = state
        receipt = a.post(f"{root}/{pending}/receipt").json()
        assert receipt["upstream_status"] == state and receipt["upstream_conversation_id"] == 17
        assert receipt["awaiting_exact_result"] is True and "answer" not in receipt
        assert fixture.calls[-1] == ("GET", f"/api/v1/chat-operations/{pending}", "actor-a", None)
    invalid_receipts = [{"operation_id": str(first)}, {"workspace_key": "foreign-topic"}, {"mode": "agent-chat"}]
    invalid_receipts += [{"conversation_id": True}, {"conversation_id": 18}] if continuation else [{"conversation_id": 0}]
    for invalid in invalid_receipts:
        fixture.receipt_overrides = invalid
        receipt = a.post(f"{root}/{pending}/receipt").json()
        assert receipt["error_code"] == "INVALID_RESPONSE" and "upstream_status" not in receipt
        assert "answer" not in receipt
    assert len([call for call in fixture.calls if call[1] == RAG]) == (2 if continuation else 1)


@pytest.mark.parametrize("variant", ["not-found", "no-knowledge"])
def test_first_turn_without_hits_cannot_become_a_parent(isolated, variant):
    a, _, run, _, _, keys, fixture = isolated
    first = uuid.uuid4()
    fixture.chat_variant = variant
    no_hit = send(a, run, keys[run], first).json()
    assert no_hit["error_code"] == "NO_MATCH" and no_hit["answer"]["zero_hits"] is True
    assert no_hit["answer"]["literature"] == []
    assert send(a, run, keys[run], uuid.uuid4(), first).status_code == 409
    assert [call[1] for call in fixture.calls] == [RAG]
