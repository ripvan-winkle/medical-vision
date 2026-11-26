"""Isolated DB checks for re-observation and the pre-dispatch durable ACK gate."""

import hashlib
import io
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from test_daily_knowledge_grants import create_approved_run, file
from test_followups import ctx  # noqa: F401

from medical_vision_api import daily_knowledge_ack as publisher
from medical_vision_api import followups, research, sample_learning
from medical_vision_api.daily_knowledge_grants import SCHEMA
from medical_vision_api.daily_knowledge_observer import observe_once
from medical_vision_api.invited_learning import load_invitation


@pytest.mark.parametrize("ctx", [("user", "admin")], indirect=True)
def test_confirmed_scope_is_required_before_dispatch(ctx, tmp_path, monkeypatch):  # noqa: F811
    user = ctx["a"]
    owner = uuid.UUID(user.get("/api/auth/me").raise_for_status().json()["id"])
    engine = ctx["engine"]
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    projection = private / "projection"
    projection.mkdir(mode=0o700)
    image = io.BytesIO()
    Image.new("RGB", (32, 24), "orange").save(image, "PNG")
    raw = image.getvalue()
    sample = private / "sample.png"
    sample.write_bytes(raw)
    sha = hashlib.sha256(raw).hexdigest()
    monkeypatch.setitem(sample_learning.REGISTERED_SAMPLE_HASHES, "sample-2", (sha, sha))
    catalog = file(private, "catalog.json", [
        {"id": f"sample-{i}", "label": f"fixture {i}", "approved": i == 2,
         "path": str(sample), "sha256": sha, "input_sha256": sha} for i in range(1, 6)
    ])
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(catalog))
    stage = research.run_stage

    def fixture_cv(name, row, prior, **kwargs):
        if name == "cv" and row["source_kind"] == "sample":
            prior = {**prior, "prepare": {"synthetic": True}}
        return stage(name, row, prior, **kwargs)

    monkeypatch.setattr(research, "run_stage", fixture_cv)
    run = uuid.UUID(create_approved_run(user))
    base = f"/api/research-runs/{run}"
    grant = {"epoch": str(uuid.uuid4()), "expires_at": int(time.time()) + 900}
    approved = file(private, "approved.json", {"owners": {str(owner): grant}})
    handoff = file(private, "client.json", {
        "query": "isolated-exact-fixture-credential-not-real",
        "actor_signing": "c1" * 32, "api_loopback": "http://127.0.0.1:35581",
    })
    secret = private / "scope-secret"
    secret.write_text("c2" * 32)
    secret.chmod(0o600)
    local = file(private, "local.json", {"schema": SCHEMA, "actors": {}})
    export = file(projection, "daily-grants.json", {"schema": SCHEMA, "actors": {}})
    ack = projection / "ack.json"
    stream = str(uuid.uuid4())
    config = file(private, "config.json", {
        "knowledge_client_file": str(handoff), "scope_secret_file": str(secret),
        "knowledge_base_url": "https://fixture.invalid:8443",
        "knowledge_approved_owners_file": str(approved), "knowledge_daily_grants_file": str(local),
        "knowledge_daily_ack": {
            "source_file": str(export), "confirmation_file": str(ack), "stream": stream,
            "write_ttl_seconds": 12, "read_ttl_seconds": 60,
        },
    })
    posted = []

    def transport(request):
        assert request.method == "POST"
        posted.append(json.loads(request.content))
        return httpx.Response(503)

    services = load_invitation(config, production=True, knowledge_transport=httpx.MockTransport(transport))
    user.app.state.generation_services = services

    def send(path=base):
        ident = str(uuid.uuid4())
        answer = user.post(path + "/followups", json={
            "base": "machine", "question": "什么是气胸？", "mode": "knowledge",
        }, headers={"Idempotency-Key": ident}).raise_for_status()
        assert answer.status_code == 202
        return ident

    role = "observer_" + uuid.uuid4().hex
    with engine.begin() as conn:
        conn.exec_driver_sql(f"CREATE ROLE {role} NOLOGIN")
        conn.exec_driver_sql(
            "GRANT SELECT ON vision_followup_turns, vision_users, vision_research_runs, "
            "vision_image_records, vision_image_inputs, vision_research_evidence, vision_research_stages "
            f"TO {role}"
        )
    select_engine = create_engine(engine.url, connect_args={"options": f"-c role={role}"})
    with select_engine.begin() as conn:
        assert conn.execute(text("SELECT current_user")).scalar_one() == role
        with pytest.raises(DBAPIError) as denied, conn.begin_nested():
            conn.execute(text("UPDATE vision_users SET disabled_at=now() WHERE id=:owner"), {"owner": owner})
        assert denied.value.orig.sqlstate == "42501"

    def observe(*, now=None):
        if now is None:
            return observe_once(select_engine, services)
        with select_engine.begin() as conn:
            conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            return publisher.observe_approved_scopes(conn, services, now=now)

    def confirmation():
        data = json.loads(export.read_text())
        revision = export.stat().st_mtime_ns
        issued = revision // 1_000_000_000
        target = {a: {**row, "expires_at": min(row["expires_at"], issued + 60)}
                  for a, row in data["actors"].items()}
        return {
            "protocol": publisher.ACK_PROTOCOL, "stream": stream, "revision_ns": revision, "issued_at": issued,
            "source_sha256": publisher.digest(data), "installed_sha256": publisher.digest({"schema": SCHEMA, "actors": target}),
            "read_lease_ceiling": issued + 60, "write_fresh_until": issued + 12,
        }

    with monkeypatch.context() as fast:
        fast.setattr(publisher, "ACK_WAIT_SECONDS", 0.02)
        ident = send()
    body = user.get(base + "/followups").raise_for_status().json()["body_key"]
    receipt = user.get(f"{base}/followup-receipts/{ident}?base=machine&body_key={body}").raise_for_status().json()
    assert receipt["status"] == "failed" and not posted
    assert observe() == 1
    initial = confirmation()
    assert observe(now=initial["revision_ns"] / 10**9 + 3.999) == 1
    assert confirmation() == initial
    assert observe(now=initial["revision_ns"] / 10**9 + 4.001) == 1
    old = confirmation()
    assert old["revision_ns"] > initial["revision_ns"] and old["source_sha256"] != initial["source_sha256"]
    file(projection, ack.name, initial)  # Delayed ACK for the superseded source.
    with monkeypatch.context() as fast:
        fast.setattr(publisher, "ACK_WAIT_SECONDS", 0.02)
        send()
    assert not posted
    file(projection, "ack.json", {**old, "installed_sha256": "f" * 64})
    with monkeypatch.context() as fast:
        fast.setattr(publisher, "ACK_WAIT_SECONDS", 0.02)
        send()
        assert not posted
        file(projection, "ack.json", {**old, "write_fresh_until": old["issued_at"] - 1})
        send()
        assert not posted
        past = export.stat().st_mtime_ns - 15_000_000_000
        os.utime(export, ns=(past, past))
        file(projection, "ack.json", confirmation())
        send()
        assert not posted
    os.utime(export, ns=(old["revision_ns"], old["revision_ns"]))
    file(projection, "ack.json", old)
    send()
    assert len(posted) == 1

    actor = services.vision_knowledge.actor(owner)
    before = json.loads(export.read_text())["actors"][actor]["scopes"][0]["scope_epoch"]
    assert observe(now=old["write_fresh_until"] - 0.001) == 1
    assert confirmation() == old
    assert observe(now=old["write_fresh_until"]) == 1
    assert confirmation()["source_sha256"] != old["source_sha256"]
    assert json.loads(export.read_text())["actors"][actor]["scopes"][0]["scope_epoch"] == before
    # Re-observation cannot reuse the earlier ACK even for the same scope.
    with monkeypatch.context() as fast:
        fast.setattr(publisher, "ACK_WAIT_SECONDS", 0.02)
        send()
    assert len(posted) == 1
    file(projection, ack.name, confirmation())
    user.app.state.knowledge_submission_enabled = False
    assert user.post(base + "/followups", json={
        "base": "machine", "question": "什么是胸腔积液？", "mode": "knowledge",
    }, headers={"Idempotency-Key": str(uuid.uuid4())}).status_code == 503

    # Default API context still requires transaction row locks. Only the observer opts out.
    with engine.begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        with pytest.raises(DBAPIError) as locked, conn.begin_nested():
            followups.context(conn, run, owner, "machine")
        assert locked.value.orig.sqlstate == "25006"

    # A concurrent edit commits between the observer's first DB read and its body check.
    # That tick remains coherent; the following tick removes the obsolete scope.
    real_context = followups.context
    commits = []

    def concurrent_body_edit(conn, run_id, account, layer, *, lock_rows=True):
        assert lock_rows is False
        assert conn.exec_driver_sql("SHOW transaction_read_only").scalar_one() == "on"
        assert conn.exec_driver_sql("SHOW transaction_isolation").scalar_one() == "repeatable read"
        assert conn.execute(text("SELECT current_user")).scalar_one() == role
        if not commits:
            with engine.begin() as writer:
                writer.execute(text("""
                    UPDATE vision_research_stages
                    SET result=jsonb_set(result,'{items,0,text}',to_jsonb(CAST(:body AS text)))
                    WHERE run_id=:run AND name='explanation'
                """), {"run": run, "body": "新的合成机稿正文"})
            commits.append(True)
        context = real_context(conn, run_id, account, layer, lock_rows=lock_rows)
        assert context["key"] == body
        return context

    with monkeypatch.context() as concurrent:
        concurrent.setattr(followups, "context", concurrent_body_edit)
        assert observe() == 1
        assert commits
    assert observe() == 0
    after_edit = json.loads(export.read_text())["actors"][actor]
    assert after_edit["epoch"] == grant["epoch"] and not after_edit["scopes"]

    file(private, approved.name, {"owners": {}})
    assert observe() == 0
    assert json.loads(export.read_text())["actors"] == {}
    assert len(posted) == 1

    # Exercise the ordinary first question on a newly created empty Run. The
    # production background dispatch waits while a separate SELECT-only process
    # observes the committed turn and a simulated delayed transport confirms it.
    file(private, approved.name, {"owners": {str(owner): grant}})
    user.app.state.knowledge_submission_enabled = True
    fresh = f"/api/research-runs/{create_approved_run(user)}"
    assert user.get(fresh + "/followups").raise_for_status().json()["items"] == []
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending = worker.submit(send, fresh)
        starts = time.monotonic()
        while observe() == 0:
            assert not pending.done() and time.monotonic() - starts < 2.0
            time.sleep(0.025)
        frame = confirmation()
        delivery = time.monotonic() + 1.2
        while time.monotonic() < delivery:
            assert observe() == 1 and confirmation() == frame
            assert len(posted) == 1
            time.sleep(0.05)
        file(projection, ack.name, frame)
        pending.result(timeout=4)
    assert len(posted) == 2

    # A real earlier account cutoff changes effective authorization even
    # though a valid ACK still exists for the previous scope.
    file(private, approved.name, {"owners": {str(owner): {**grant, "expires_at": int(time.time()) + 30}}})
    assert observe() == 0
    assert confirmation()["source_sha256"] != frame["source_sha256"]
    assert not json.loads(export.read_text())["actors"][actor]["scopes"]
    with monkeypatch.context() as fast:
        fast.setattr(publisher, "ACK_WAIT_SECONDS", 0.02)
        denied = user.post(fresh + "/followups", json={
            "base": "machine", "question": "什么是胸腔积液？", "mode": "knowledge",
        }, headers={"Idempotency-Key": str(uuid.uuid4())})
    assert denied.status_code == 403 and len(posted) == 2
    select_engine.dispose()
    with engine.begin() as conn:
        conn.exec_driver_sql(f"DROP OWNED BY {role}")
        conn.exec_driver_sql(f"DROP ROLE {role}")

@pytest.mark.parametrize(("completion", "expected"), [(3.999, True), (4.0, False), (4.005, False)])
def test_write_ack_absolute_wait_deadline(monkeypatch, completion, expected):
    clock = SimpleNamespace(now=0.0)
    calls = []
    ack = publisher.DailyKnowledgeAck(SimpleNamespace(source_file=None), None)

    def permits(binding, *, write):
        assert binding == {} and write is True
        calls.append(clock.now)
        # A private read or digest check may run across the deadline.
        clock.now = completion
        return True

    monkeypatch.setattr(ack, "permits", permits)
    monkeypatch.setattr(publisher, "time", SimpleNamespace(monotonic=lambda: clock.now))
    assert ack.wait_for_write({}) is expected
    assert calls == [0.0]


def test_write_ack_never_polls_after_a_sleep_overshoot(monkeypatch):
    clock = SimpleNamespace(now=0.0)
    ack = publisher.DailyKnowledgeAck(SimpleNamespace(source_file=None), None)
    calls = []

    def permits(binding, *, write):
        calls.append(clock.now)
        return clock.now >= 4.005

    def sleep(seconds):
        assert 0 < seconds <= publisher.ACK_POLL_SECONDS
        clock.now = round(clock.now + seconds, 9)
        if clock.now == publisher.ACK_WAIT_SECONDS:
            clock.now += 0.007

    monkeypatch.setattr(ack, "permits", permits)
    monkeypatch.setattr(publisher, "time", SimpleNamespace(monotonic=lambda: clock.now, sleep=sleep))
    assert not ack.wait_for_write({})
    assert clock.now == pytest.approx(4.007)
    assert all(t < 4.0 for t in calls)
