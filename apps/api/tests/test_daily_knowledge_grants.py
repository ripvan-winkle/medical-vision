import hashlib
import hmac
import io
import json
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from PIL import Image
from sqlalchemy import text
from test_followups import ORIGIN, ctx  # noqa: F401

from medical_vision_api import followups, research, sample_learning
from medical_vision_api.daily_knowledge_grants import SCHEMA, DailyKnowledgeGrants
from medical_vision_api.invited_learning import load_invitation, private_read
from medical_vision_api.vision_knowledge import PROTOCOL, SCOPE_FIELDS


def file(directory, name, value):
    path = directory / name
    path.write_text(json.dumps(value))
    path.chmod(0o600)
    return path


def create_approved_run(who):
    staged = who.post("/api/image-inputs", data={"sample_id": "sample-2"}).raise_for_status().json()["id"]
    record = who.post(f"/api/image-inputs/{staged}/confirm", json={"confirmed": True}).raise_for_status().json()["id"]
    run = who.post(f"/api/image-records/{record}/run").raise_for_status().json()["id"]
    assert who.get(f"/api/research-runs/{run}").raise_for_status().json()["status"] == "succeeded"
    return run


@pytest.mark.parametrize("ctx", [("user", "admin")], indirect=True)
def test_production_daily_unpinned_owned_sample_and_readback(ctx, tmp_path, monkeypatch):  # noqa: F811
    user, other = ctx["a"], ctx["b"]
    owner = user.get("/api/auth/me").raise_for_status().json()["id"]
    engine = ctx["engine"]
    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    stream = io.BytesIO()
    Image.new("RGB", (32, 24), "orange").save(stream, "PNG")
    asset = directory / "approved.png"
    asset.write_bytes(stream.getvalue())
    sha = hashlib.sha256(asset.read_bytes()).hexdigest()
    fixture_source = sha
    fixture_stage = research.run_stage

    def fixture_cv(name, row, prior, **kwargs):
        if name == "cv" and row["source_kind"] == "sample":
            return fixture_stage(name, row, {**prior, "prepare": {"synthetic": True}}, **kwargs)
        return fixture_stage(name, row, prior, **kwargs)

    monkeypatch.setattr(research, "run_stage", fixture_cv)
    monkeypatch.setitem(sample_learning.REGISTERED_SAMPLE_HASHES, "sample-2", (fixture_source, sha))
    catalog = file(directory, "samples.json", [{
        "id": f"sample-{i}", "label": f"fixture {i}", "approved": i == 2,
        "path": str(asset), "sha256": sha, "input_sha256": fixture_source,
    } for i in range(1, 6)])
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(catalog))
    signing_key = b"s" * 32
    handoff = file(directory, "knowledge.json", {
        "query": "fixture-only-production-shape-token",
        "actor_signing": signing_key.hex(), "api_loopback": "http://127.0.0.1:55771",
    })
    secret = directory / "scope-secret"
    secret.write_text((b"t" * 32).hex())
    secret.chmod(0o600)
    epoch = str(uuid.uuid4())
    expiry = int(time.time()) + 900
    approved = file(directory, "approved.json", {"owners": {owner: {"epoch": epoch, "expires_at": expiry}}})
    snapshot = file(directory, "daily.json", {"schema": SCHEMA, "actors": {}})
    config = file(directory, "config.json", {
        "knowledge_client_file": str(handoff), "scope_secret_file": str(secret),
        "knowledge_base_url": "https://vision-knowledge.internal.test:8443",
        "knowledge_approved_owners_file": str(approved), "knowledge_daily_grants_file": str(snapshot),
    })

    operations = {}
    seen = []
    answer = "隔离资料提供的通用定义。 [来源1]"
    passage = "Synthetic authorized public excerpt."
    citation_fixture = json.loads((Path(__file__).parent / "fixtures/vision-knowledge-v66-contract.json").read_bytes())
    source_template = citation_fixture["response_examples"]["citation_get"]

    def upstream(request):
        scope = {name: request.headers[f"x-vision-{name}"] for name in SCOPE_FIELDS}
        signed = "\n".join((PROTOCOL, request.method, request.url.path, *scope.values(),
                             request.headers["x-vision-time"], hashlib.sha256(request.content).hexdigest()))
        assert hmac.compare_digest(request.headers["x-vision-signature"], hmac.digest(signing_key, signed.encode(), "sha256").hex())
        by_actor = json.loads(snapshot.read_text())["actors"]
        grant = by_actor.get(scope["actor"])
        if not grant or not grant["enabled"] or grant["expires_at"] <= int(time.time()):
            return httpx.Response(403)
        selected = next((entry for entry in grant["scopes"]
                         if all(entry[name.replace("-", "_")] == scope[name] for name in SCOPE_FIELDS[1:])), None)
        if not selected:
            return httpx.Response(403)
        if request.method == "POST":
            assert grant["epoch"] == epoch and selected["sample_id"] == "sample-2"
            payload = json.loads(request.content)
            assert set(payload) == {"operation_id", "question", "labels"}
            operation = payload["operation_id"]
            assert operation not in operations
            seen.append(payload)
            excerpt = {k: v for k, v in source_template.items() if k not in {"excerpt", "operation_id", "citation_id"}}
            excerpt.update(label=payload["labels"][0], excerpt_sha256=hashlib.sha256(passage.encode()).hexdigest())
            excerpt["citation_id"] = hashlib.sha256(json.dumps(
                [operation, excerpt], ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            ).encode()).hexdigest()
            receipt = {"operation_id": operation, "parent_operation_id": None, "state": "complete", "retrieval_status": "hit",
                           "retrieval_run_id": str(uuid.uuid4()), "retrieval_source": "milvus", "retrieval_executed": True,
                           "provider_admissions": 1, "response": answer, "citations": [excerpt],
                           "answer_sha256": hashlib.sha256(answer.encode()).hexdigest()}
            operations[operation] = (scope, selected["scope_epoch"], receipt)
            return httpx.Response(202, json={**receipt, "state": "unknown", "retrieval_status": "pending",
                                             "retrieval_executed": False, "response": None, "citations": [],
                                             "provider_admissions": 0})
        parts = request.url.path.split("/")
        operation = parts[5]
        bound_scope, admitted_epoch, receipt = operations[operation]
        if scope != bound_scope or selected["scope_epoch"] != admitted_epoch:
            return httpx.Response(404)
        if len(parts) == 8 and parts[6] == "citations":
            original = receipt["citations"][0]
            assert parts[-1] == original["citation_id"]
            return httpx.Response(200, json={**original, "operation_id": operation, "excerpt": passage})
        assert len(parts) == 6
        return httpx.Response(200, json=receipt)

    services = load_invitation(config, production=True, knowledge_transport=httpx.MockTransport(upstream))
    user.app.state.generation_services = other.app.state.generation_services = services
    # Both records are created after this owner's approval exists. No scope is pre-bound in the snapshot.
    run = create_approved_run(user)
    foreign = create_approved_run(other)
    private = ctx["runs"][0]  # The original fixture upload has exactly the same bytes as the approved copy.
    base = f"/api/research-runs/{run}"

    def mode(who, target):
        return who.get(f"/api/research-runs/{target}/followup-modes").raise_for_status().json()["modes"]["knowledge"]

    def send(who, target, question, operation=None):
        return who.post(f"/api/research-runs/{target}/followups", headers={"Idempotency-Key": operation or str(uuid.uuid4())},
                        json={"base": "machine", "question": question, "mode": "knowledge"})

    with engine.begin() as conn:
        scope = followups.context(conn, uuid.UUID(run), uuid.UUID(owner), "machine")
        assert scope["source_snapshot"]["is_synthetic"] is False
        assert scope["source_snapshot"]["source_kind"] == "sample"
        assert scope["source_snapshot"]["input_sha256"] == sha
        assert followups.sample_for_body(scope)
        assert services.grants.knowledge_approval(owner)
        assert followups.production_knowledge_approval(services, owner, run, "machine", scope)
    assert mode(user, run) == "isolated"
    assert mode(other, foreign) == "approval_required"
    assert mode(user, private) == "approval_required"
    assert send(other, foreign, "什么是气胸？").status_code == 403
    assert send(other, run, "什么是气胸？").status_code == 404
    assert send(user, private, "什么是气胸？").status_code == 403
    assert seen == [] and json.loads(snapshot.read_text())["actors"] == {}
    old_evidence = []
    for question in ("胸膜腔积液的液体一般积在哪个部位？", "气胸这种术语指什么？"):
        operation = str(uuid.uuid4())
        posted = send(user, run, question, operation).raise_for_status()
        assert posted.status_code == 202
        turn = posted.json()["id"]
        state = user.get(base + "/followups?history_view=true").raise_for_status().json()
        assert any(x["operation_id"] == operation and x["status"] == "awaiting_receipt" for x in state["items"])
        key = state["body_key"]
        path = f"{base}/followup-receipts/{operation}?base=machine&body_key={key}"
        read = user.get(path).raise_for_status().json()
        assert read["operation_id"] == operation and read["status"] == "succeeded"
        citation = read["turn"]["answer"]["literature"][0]["id"]
        link = f"{base}/followups/{turn}/literature/{citation}?base=machine&body_key={key}"
        assert user.get(link).raise_for_status().json()["citation"]["excerpt"] == passage
        assert send(user, run, question, operation).json() == {"id": turn, "created": False}
        old_evidence.append((path, link, operation))
    assert len(seen) == 2 and seen[0]["operation_id"] != seen[1]["operation_id"]
    assert len({record[1] for record in operations.values()}) == 1

    user.app.state.knowledge_submission_enabled = False
    assert mode(user, run) == "not_configured"
    assert send(user, run, "什么是气胸？").status_code == 503
    for path, link, operation in old_evidence:
        assert user.get(path).json()["operation_id"] == operation
        assert user.get(link).status_code == 200
    user.app.state.knowledge_submission_enabled = True

    asset.write_bytes(b"changed fixture bytes")
    assert mode(user, run) == "approval_required"
    assert send(user, run, "什么是气胸？").status_code == 403
    asset.write_bytes(stream.getvalue())
    snapshot.chmod(0o644)
    assert mode(user, run) == "approval_required"
    assert send(user, run, "什么是气胸？").status_code == 403
    snapshot.chmod(0o600)
    assert len(seen) == 2

    # A write accepted by the API still must not reach the upstream if publication fails.
    original_issue = services.grants.daily.issue

    def cannot_publish(*args):
        raise OSError("isolated publication failure")

    monkeypatch.setattr(services.grants.daily, "issue", cannot_publish)
    rejected_id = str(uuid.uuid4())
    assert send(user, run, "什么是气胸？", rejected_id).status_code == 202
    rejected = user.get(f"{base}/followup-receipts/{rejected_id}?base=machine&body_key={key}").json()
    assert rejected["status"] == "failed" and rejected["turn"]["error_code"] == "not_authorized"
    assert len(seen) == 2
    monkeypatch.setattr(services.grants.daily, "issue", original_issue)

    # The approval deadline also applies after waiting on the private snapshot lock.
    original_datetime = followups.datetime

    class ExpiredDispatchClock:
        @staticmethod
        def now(zone):
            return original_datetime.now(zone) + timedelta(seconds=61)

    def wait_over_deadline(binding, approval, still_approved):
        with monkeypatch.context() as advance:
            advance.setattr(followups, "datetime", ExpiredDispatchClock)
            return original_issue(binding, approval, still_approved)

    monkeypatch.setattr(services.grants.daily, "issue", wait_over_deadline)
    assert send(user, run, "什么是气胸？").status_code == 202
    assert len(seen) == 2
    monkeypatch.setattr(services.grants.daily, "issue", original_issue)

    # Hold the lock in another OS process while a normal API dispatch attempts to publish.
    lock_file = snapshot.with_name(f".{snapshot.name}.lock")
    holder = (
        "import fcntl, sys; lock = open(sys.argv[1], 'r+b'); "
        "fcntl.flock(lock, fcntl.LOCK_EX); print('held', flush=True); sys.stdin.read()"
    )
    with subprocess.Popen(
        [sys.executable, "-c", holder, str(lock_file)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        text=True,
    ) as lock_process:
        worker = ThreadPoolExecutor(max_workers=1)
        try:
            assert lock_process.stdout.readline().strip() == "held"
            locked_id = str(uuid.uuid4())
            start = time.monotonic()
            pending = worker.submit(send, user, run, "什么是气胸？", locked_id)
            # A different signed-in account can still read its own Run during lock contention.
            assert other.get(f"/api/research-runs/{foreign}").status_code == 200
            assert pending.result(timeout=3).status_code == 202
            assert 0.5 < time.monotonic() - start < 3
            assert lock_process.poll() is None
            rejected = user.get(f"{base}/followup-receipts/{locked_id}?base=machine&body_key={key}").json()
            assert rejected["status"] == "failed" and rejected["turn"]["error_code"] == "not_authorized"
            assert len(seen) == 2
        finally:
            lock_process.stdin.close()
            worker.shutdown()

    # Give the generic answer summary fixture a valid local E reference so the test can
    # exercise a previously saved snapshot with daily provenance.
    with engine.begin() as conn:
        assert followups.recent_public_context(conn, uuid.UUID(owner), uuid.UUID(run), services=services)
        conn.execute(text("""
            UPDATE vision_followup_turns SET answer=jsonb_set(answer,'{references}','["E3"]')
            WHERE id=:id
        """), {"id": uuid.UUID(turn)})
    summary_request = {"base": "machine", "kind": "answer", "turn_id": turn}
    saved_source = user.post(base + "/summary-sources", json=summary_request).raise_for_status().json()["source"]
    draft = user.get(base + "/draft").raise_for_status().json()
    draft_request = {
        "base": draft["base"], "expected_revision": 0, "base_revision_id": None,
        "items": {f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)},
        "note": "", "summary": [saved_source],
    }
    user.put(base + "/draft", json=draft_request,
             headers={"Idempotency-Key": str(uuid.uuid4())}).raise_for_status()
    assert answer in user.get(base + "/draft").text
    head = user.get(base + "/revision-head").raise_for_status().json()
    formal = {"base_revision_id": None, "source_digest": head["source_digest"],
              "items": draft_request["items"], "note": "日常摘要授权测试", "summary": [saved_source]}
    saved_revision = user.post(base + "/revisions", json=formal,
                               headers={"Idempotency-Key": str(uuid.uuid4())}).raise_for_status().json()
    revision_url = base + "/revisions/" + saved_revision["revision"]["id"]
    attempt = user.get(revision_url + "/report/attempts").raise_for_status().json()["items"][0]["id"]
    report_url = f"{revision_url}/report/attempts/{attempt}/snapshot"
    assert answer in user.get(report_url).raise_for_status().text
    quote = {
        "run_id": run, "base": "machine", "kind": "answer", "reference": turn,
        "body_sha256": hashlib.sha256(answer.encode()).hexdigest(), "start": 0, "end": len(answer), "text": answer,
    }
    with engine.begin() as conn:
        from medical_vision_api.followup_quotes import Quote, freeze_quotes

        conn_owner, conn_run = uuid.UUID(owner), uuid.UUID(run)
        record = followups.owned_record(conn, conn_run, conn_owner)
        assert freeze_quotes(conn, conn_owner, record, [Quote.model_validate(quote)], followups.context, services)
    quote_request = {"base": "machine", "question": "请说明引用内容", "quotes": [quote]}
    quoted_turn = user.post(base + "/followups", json=quote_request,
                            headers={"Idempotency-Key": str(uuid.uuid4())}).raise_for_status().json()["id"]
    quote_url = f"{base}/followups/{quoted_turn}/quotes/0"
    assert answer in user.get(quote_url).raise_for_status().text
    user.app.state.followup_streaming = True
    events_url = f"{base}/followup-events/{old_evidence[0][2]}?base=machine&body_key={key}"
    assert '"status":"succeeded"' in user.get(events_url).raise_for_status().text

    # Explicit isolated withdrawal: first withdraw the local authority, then the reader's exact scope.
    frozen_scope, frozen_epoch, _ = next(iter(operations.values()))
    initial = {"epoch": epoch, "expires_at": expiry}
    file(directory, "approved.json", {"owners": {
        owner: {**initial, "withdrawn_revisions": [frozen_scope["body-revision"]]},
    }})
    services.grants.daily.withdraw(frozen_scope)
    for endpoint in ("/followups", "/record-followups"):
        view = user.get(base + endpoint).raise_for_status()
        assert answer not in view.text
        assert not any(item.get("answer") for item in view.json()["items"] if item.get("vision_knowledge"))

    assert user.get(revision_url).status_code == 403
    assert user.get(report_url).status_code == 403
    assert answer not in user.get(base + "/revision-head").raise_for_status().text
    assert user.get(quote_url).status_code == 404
    assert user.post(base + "/followups", json=quote_request,
                     headers={"Idempotency-Key": str(uuid.uuid4())}).status_code == 404
    assert user.post(base + "/summary-sources", json=summary_request).status_code == 404
    assert user.get(base + "/draft").raise_for_status().json()["draft"]["content"]["summary"] == []
    assert '"status":"unavailable"' in user.get(events_url).raise_for_status().text
    with engine.begin() as conn:
        assert not followups.recent_public_context(conn, uuid.UUID(owner), uuid.UUID(run), services=services)
        assert conn.execute(text("SELECT answer->>'text' FROM vision_followup_turns WHERE id=:id"),
                            {"id": uuid.UUID(turn)}).scalar_one() == answer
    assert mode(user, run) == "approval_required"
    assert send(user, run, "什么是气胸？").status_code == 403
    assert user.get(old_evidence[0][0]).status_code == 403
    assert user.get(old_evidence[0][1]).status_code == 403
    assert len(seen) == 2

    file(directory, "approved.json", {"owners": {owner: initial}})
    clarify = send(user, run, "刚才这段出自哪里？").raise_for_status().json()["id"]
    clarified = next(item for item in user.get(base + "/followups").json()["items"] if item["id"] == clarify)
    assert "请说明你想问的术语" in clarified["answer"]["text"]
    assert len(seen) == 2
    assert send(user, run, "气胸是什么意思？").status_code == 202
    assert len(seen) == 3
    assert list(operations.values())[-1][1] != frozen_epoch
    assert user.get(old_evidence[0][0]).status_code == 403
    assert user.get(old_evidence[0][1]).status_code == 403

    actor = services.vision_knowledge.actor(owner)
    other.post("/api/users/" + owner + "/disable", headers=ORIGIN).raise_for_status()
    assert json.loads(snapshot.read_text())["actors"][actor]["enabled"] is False
    assert json.loads(snapshot.read_text())["actors"][actor]["scopes"] == []
    assert user.get(old_evidence[0][0]).status_code == 401 and len(seen) == 3
    assert json.loads(approved.read_text())["owners"][owner]["epoch"] == epoch


def test_scope_publisher_concurrent_issue_and_tombstone(tmp_path):
    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    path = file(directory, "grants.json", {"schema": SCHEMA, "actors": {}})
    grants = DailyKnowledgeGrants(path, private_read)
    actors = [str(uuid.uuid4()), str(uuid.uuid4())]
    scopes = [{**{k: str(uuid.uuid4()) for k in SCOPE_FIELDS}, "actor": actors[i % 2],
               "body-revision": uuid.uuid4().hex * 2} for i in range(8)]
    approval = {"sample_id": "sample-2", "approval_epoch": str(uuid.uuid4()),
                "expires_at": int(time.time()) + 60}
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda scope: grants.issue(scope, approval, lambda: True), scopes))
    original = grants.read()
    assert [len(original["actors"][key]["scopes"]) for key in actors] == [4, 4]
    grants.issue(scopes[0], approval, lambda: True)
    assert grants.read() == original
    with pytest.raises(ValueError, match="approval changed"):
        grants.issue(scopes[0], approval, lambda: False)
    replaced = {**scopes[0], "body-revision": uuid.uuid4().hex * 2}
    grants.issue(replaced, approval, lambda: True)
    current = grants.read()["actors"]
    old_scopes = original["actors"][actors[0]]["scopes"]
    updated_scopes = current[actors[0]]["scopes"]
    previous = next(item for item in old_scopes if item["run"] == scopes[0]["run"])
    replacement = next(item for item in updated_scopes if item["run"] == replaced["run"])
    assert replacement["body_revision"] == replaced["body-revision"]
    assert replacement["scope_epoch"] != previous["scope_epoch"]
    assert len(updated_scopes) == 4
    grants.withdraw(scopes[0])
    assert grants.read()["actors"] == current
    grants.withdraw(replaced)
    assert len(grants.read()["actors"][actors[0]]["scopes"]) == 3
    assert grants.read()["actors"][actors[1]] == original["actors"][actors[1]]
    grants.revoke(actors[0])
    assert not grants.can_issue(actors[0], approval)
    with pytest.raises(ValueError, match="reapproved"):
        grants.issue(scopes[0], approval, lambda: True)
    renewed = {**approval, "approval_epoch": str(uuid.uuid4())}
    grants.issue(scopes[0], renewed, lambda: True)
    after = grants.read()["actors"]
    assert after[actors[1]] == original["actors"][actors[1]]
    assert all(s["scope_epoch"] != after[actors[0]]["scopes"][0]["scope_epoch"]
               for s in original["actors"][actors[0]]["scopes"])
