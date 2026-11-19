import json
import uuid
from datetime import UTC, datetime

import pytest
from fastapi import HTTPException

from medical_vision_api import grounded_followups as g
from medical_vision_api import v19_grounded_service as svc


def binding():
    return {
        "permit_id": str(uuid.uuid4()),
        "batch_id": str(uuid.uuid4()),
        "source_completed_delivery_id": str(uuid.uuid4()),
        "source_snapshot_digest": "a" * 64,
    }


def test_private_manifest_exact(monkeypatch, tmp_path):
    b = binding()
    digest = "d" * 64
    path = tmp_path / "diagnostic.json"
    manifest = dict(
        contract="vision-v19-completed-failed-retest-v1", request_digest=digest, **b
    )
    path.write_text(json.dumps(manifest))
    path.chmod(0o600)
    monkeypatch.setenv("VISION_V19_DIAGNOSTIC_MANIFEST", str(path))
    monkeypatch.delenv("VISION_V19_ENABLE_REAL", raising=False)
    assert not svc.authorized_diagnostic_retest(digest, b)
    monkeypatch.setenv("VISION_V19_ENABLE_REAL", "1")
    assert svc.authorized_diagnostic_retest(digest, b)
    for k in b:
        assert not svc.authorized_diagnostic_retest(digest, {**b, k: "bad"})
    assert not svc.authorized_diagnostic_retest("e" * 64, b)
    assert not svc.authorized_diagnostic_retest(digest, {**b, "extra": True})
    path.write_text(json.dumps({**manifest, "extra": True}))
    assert not svc.authorized_diagnostic_retest(digest, b)
    path.write_text(json.dumps(manifest))
    path.chmod(0o644)
    assert not svc.authorized_diagnostic_retest(digest, b)


class Result:
    def __init__(self, row=None):
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row

    def one(self):
        return self.row


class Conn:
    def __init__(self, permit, old):
        self.permit, self.old = permit, old
        self.prior = None
        self.old_status = "consumed"
        self.inflight = False
        self.conflict = False
        self.writes = []
        self.queries = []

    def execute(self, sql, params=None):
        q = str(sql)
        self.queries.append(q)
        if q.startswith(("INSERT", "UPDATE")):
            self.writes.append((q, params))
            return Result()
        if "pg_advisory" in q:
            return Result()
        if "SELECT * FROM vision_grounded_diagnostic_permits" in q:
            return Result(self.permit)
        if "SELECT * FROM vision_grounded_recovery_deliveries WHERE id=" in q:
            return Result(self.old)
        if "SELECT status FROM vision_grounded_recovery_permits" in q:
            return Result({"status": self.old_status})
        if "SELECT * FROM vision_grounded_diagnostic_deliveries" in q:
            return Result(self.prior)
        if "status='inflight'" in q:
            return Result((1,) if self.inflight else None)
        if "SELECT 1 FROM" in q:
            return Result((1,) if self.conflict else None)
        raise AssertionError(q)


@pytest.fixture
def setup(monkeypatch):
    owner, run, permit, old_id, op = (uuid.uuid4() for _ in range(5))
    sources = {"payload": {"question": "test"}}
    old = {
        "id": old_id,
        "permit_id": uuid.uuid4(),
        "owner_id": owner,
        "run_id": run,
        "body_key": "machine",
        "request_digest": "d" * 64,
        "status": "failed",
        "provider_http": 200,
        "error_code": "invalid_response:response_json_invalid",
        "finished_at": datetime.now(UTC),
        "source_snapshot": sources,
        "question": "test",
    }
    p = {
        "id": permit,
        "batch_id": uuid.uuid4(),
        "source_completed_delivery_id": old_id,
        "request_digest": "d" * 64,
        "source_snapshot_digest": g.snapshot_digest(sources),
        "status": "authorized",
        "authorization_record": {
            "user_message_id": "explicit",
            "risk_acknowledged": True,
            "local_inflight_zero_verified_at": "now",
        },
    }
    conn = Conn(p, old)
    monkeypatch.setattr(g, "authorized_diagnostic_retest", lambda *args: True)
    return conn, (conn, owner, run, {"key": "machine"}, sources, "d" * 64, permit, op)


def test_claim_consumes_only_new_permit(setup):
    conn, args = setup
    result, b = g.claim_diagnostic(*args)
    assert result["created"]
    assert b["source_completed_delivery_id"] == str(conn.old["id"])
    assert len(conn.writes) == 2
    assert "INSERT INTO vision_grounded_diagnostic_deliveries" in conn.writes[0][0]
    assert "UPDATE vision_grounded_diagnostic_permits" in conn.writes[1][0]
    assert "pg_advisory" in conn.queries[0]


@pytest.mark.parametrize(
    "key,value",
    [
        ("status", "unknown"),
        ("status", "inflight"),
        ("status", "approved"),
        ("provider_http", 500),
        ("error_code", "provider_error"),
        ("error_code", "invalid_responsex"),
        ("finished_at", None),
        ("owner_id", uuid.uuid4()),
        ("run_id", uuid.uuid4()),
        ("body_key", "v1"),
        ("request_digest", "e" * 64),
        ("source_snapshot", {"changed": True}),
    ],
)
def test_bad_source_rejected(setup, key, value):
    conn, args = setup
    conn.old[key] = value
    with pytest.raises(HTTPException):
        g.claim_diagnostic(*args)
    assert not conn.writes


@pytest.mark.parametrize(
    "mutation",
    [
        "consumed",
        "revoked",
        "prepared",
        "snapshot",
        "digest",
        "record",
        "old_permit",
        "inflight",
        "operation",
    ],
)
def test_permit_gates(setup, mutation):
    conn, args = setup
    if mutation in ("consumed", "revoked", "prepared"):
        conn.permit["status"] = mutation
    elif mutation == "snapshot":
        conn.permit["source_snapshot_digest"] = "b" * 64
    elif mutation == "digest":
        conn.permit["request_digest"] = "b" * 64
    elif mutation == "record":
        conn.permit["authorization_record"] = {}
    elif mutation == "old_permit":
        conn.old_status = "authorized"
    elif mutation == "inflight":
        conn.inflight = True
    else:
        conn.conflict = True
    with pytest.raises(HTTPException):
        g.claim_diagnostic(*args)
    assert not conn.writes


@pytest.mark.parametrize("status", ["unknown", "inflight", "failed", "approved"])
def test_existing_delivery_never_resends(setup, status):
    conn, args = setup
    conn.permit["status"] = "consumed"
    conn.prior = {
        "id": uuid.uuid4(),
        "permit_id": conn.permit["id"],
        "owner_id": conn.old["owner_id"],
        "status": status,
    }
    result, _ = g.claim_diagnostic(*args)
    assert result == {"id": str(conn.prior["id"]), "created": False, "status": status}
    assert not conn.writes


def test_manifest_rechecked_at_claim(setup, monkeypatch):
    conn, args = setup
    monkeypatch.setattr(g, "authorized_diagnostic_retest", lambda *args: False)
    with pytest.raises(HTTPException):
        g.claim_diagnostic(*args)
    assert not conn.writes


def test_send_does_not_fall_back_to_ordinary(monkeypatch):
    monkeypatch.setattr(svc, "encoded", lambda payload: b"{}")
    monkeypatch.setattr(svc, "authorized_digest", lambda _: True)
    monkeypatch.setattr(
        svc, "configuration", lambda: pytest.fail("no network config allowed")
    )
    monkeypatch.delenv("VISION_V19_ENABLE_REAL", raising=False)
    with pytest.raises(svc.GroundedError, match="not_authorized"):
        svc.send({}, diagnostic_retest=binding())
    with pytest.raises(svc.GroundedError, match="not_authorized"):
        svc.send({}, diagnostic_retest={}, recovery={})


class Engine:
    def __init__(self):
        self.writes = []

    def begin(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params):
        self.writes.append((str(sql), params))


@pytest.mark.parametrize("outcome", ["success", "unknown", "invalid"])
def test_complete_uses_only_diagnostic_target(monkeypatch, outcome):
    engine = Engine()
    b = binding()
    payload = {"synthetic": "local"}

    def send(p, **kwargs):
        assert p is payload and kwargs == {"diagnostic_retest": b}
        if outcome == "unknown":
            raise svc.GroundedError("unknown")
        if outcome == "invalid":
            raise svc.GroundedError(
                "invalid_response", 200, "invalid_json", {"safe": "diagnostic"}
            )
        return {"text": "资料不构成诊断", "references": ["E1"]}, 200

    monkeypatch.setattr(g, "send", send)
    g.complete(engine, uuid.uuid4(), payload, diagnostic_retest=b)
    assert all(
        "vision_grounded_followups" not in q
        and "vision_grounded_recovery_deliveries" not in q
        for q, _ in engine.writes
    )
    query, params = engine.writes[-1]
    assert "UPDATE vision_grounded_diagnostic_deliveries" in query
    assert (
        params["status"]
        == {"success": "pending_review", "unknown": "unknown", "invalid": "failed"}[
            outcome
        ]
    )
    if outcome == "invalid":
        assert engine.writes[0][1]["kind"] == "diagnostic"


def test_complete_rejects_ambiguous_target(monkeypatch):
    monkeypatch.setattr(g, "send", lambda *a, **k: pytest.fail("must not send"))
    with pytest.raises(ValueError):
        g.complete(Engine(), uuid.uuid4(), {}, recovery={}, diagnostic_retest={})


@pytest.mark.parametrize(
    "change",
    [
        None,
        "source_status",
        "old_permit_status",
        "source_snapshot_digest",
        "request_digest",
        "status",
        "source_snapshot",
    ],
)
def test_preview_rechecks_source_and_manifest(setup, monkeypatch, change):
    conn, args = setup
    row = {
        **conn.permit,
        "source_snapshot": conn.old["source_snapshot"],
        "source_status": "failed",
        "provider_http": 200,
        "error_code": "invalid_response",
        "finished_at": conn.old["finished_at"],
        "old_permit_status": "consumed",
    }
    if change:
        row[change] = {} if change == "source_snapshot" else "changed"

    class PreviewConn:
        def execute(self, *args):
            return Result(row)

    result = g.diagnostic_preview(
        PreviewConn(), args[1], args[2], "machine", args[5], args[4]
    )
    assert result["authorized"] is (change is None)
    assert result["source_completed_delivery_id"] == str(conn.old["id"])


def test_view_discloses_history_link_without_failed_content(setup):
    conn, _ = setup
    row = {
        **conn.old,
        "diagnostic_batch_id": uuid.uuid4(),
        "source_completed_delivery_id": conn.old["id"],
        "created_at": datetime.now(UTC),
        "response": {"text": "private unapproved"},
    }
    item = g.view(row)
    assert item["source_completed_delivery_id"] == str(conn.old["id"])
    assert "answer" not in item and "sources" not in item
