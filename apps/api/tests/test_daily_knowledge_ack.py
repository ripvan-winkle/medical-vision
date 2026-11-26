"""Isolated DB checks for re-observation and the pre-dispatch durable ACK gate."""

import hashlib
import io
import json
import os
import time
import uuid

import httpx
import pytest
from PIL import Image
from test_daily_knowledge_grants import create_approved_run, file
from test_followups import ctx  # noqa: F401

from medical_vision_api import daily_knowledge_ack as publisher
from medical_vision_api import research, sample_learning
from medical_vision_api.daily_knowledge_grants import SCHEMA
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
    monkeypatch.setattr(publisher, "ACK_WAIT_SECONDS", 0.02)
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

    def send():
        ident = str(uuid.uuid4())
        answer = user.post(base + "/followups", json={
            "base": "machine", "question": "什么是气胸？", "mode": "knowledge",
        }, headers={"Idempotency-Key": ident}).raise_for_status()
        assert answer.status_code == 202
        return ident

    def observe(*, now=None):
        with engine.connect() as conn:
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

    ident = send()
    body = user.get(base + "/followups").raise_for_status().json()["body_key"]
    receipt = user.get(f"{base}/followup-receipts/{ident}?base=machine&body_key={body}").raise_for_status().json()
    assert receipt["status"] == "failed" and not posted
    assert observe() == 1
    old = confirmation()
    file(projection, "ack.json", {**old, "installed_sha256": "f" * 64})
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
    assert observe(now=int(time.time()) + 3) == 1
    assert json.loads(export.read_text())["actors"][actor]["scopes"][0]["scope_epoch"] == before
    # Re-observation cannot reuse the earlier ACK even for the same scope.
    send()
    assert len(posted) == 1
    file(projection, ack.name, confirmation())
    user.app.state.knowledge_submission_enabled = False
    assert user.post(base + "/followups", json={
        "base": "machine", "question": "什么是胸腔积液？", "mode": "knowledge",
    }, headers={"Idempotency-Key": str(uuid.uuid4())}).status_code == 503

    file(private, approved.name, {"owners": {}})
    assert observe() == 0
    assert json.loads(export.read_text())["actors"] == {}
    assert len(posted) == 1
