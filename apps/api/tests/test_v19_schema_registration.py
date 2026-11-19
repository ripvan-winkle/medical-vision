"""No network: finite repair manifest, exact failed-source binding and one-use guard."""

import copy
import json
import uuid
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from medical_vision_api import v19_schema_repair as r
from medical_vision_api.v19_grounded_service import authorized_digest
from medical_vision_api.v19_quality_registration import payload_digest


def fixture(tmp_path, monkeypatch):
    ids = [str(uuid.uuid4()) for _ in range(4)]
    item = {
        "request_digest": "a" * 64,
        "payload_digest": "b" * 64,
        "source_snapshot_digest": "c" * 64,
        "source_request_digest": "d" * 64,
        "source_attempt_id": ids[0],
        "owner_id": ids[1],
        "run_id": ids[2],
        "body_key": "machine:v1",
        "case": "V19-N02",
        "error_code": r.ERRORS["V19-N02"],
        "max_deliveries": 1,
    }
    manifest = {
        "contract": r.VERSION, "batch_id": ids[3], "purpose": r.PURPOSE, "requests": [item]
    }
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps(manifest))
    p.chmod(0o600)
    monkeypatch.setenv("VISION_V19_APPROVED_MANIFEST", str(p))
    return p, manifest, item


def test_manifest_explicit_and_real_disabled(tmp_path, monkeypatch):
    p, _m, i = fixture(tmp_path, monkeypatch)
    assert r.registration(i["request_digest"])["purpose"] == r.PURPOSE
    monkeypatch.delenv("VISION_V19_ENABLE_REAL", raising=False)
    assert not authorized_digest(i["request_digest"])
    monkeypatch.setenv("VISION_V19_ENABLE_REAL", "1")
    assert authorized_digest(i["request_digest"])
    p.chmod(0o644)
    assert not authorized_digest(i["request_digest"])


@pytest.mark.parametrize(
    "change",
    [
        "unknown",
        "limit",
        "duplicate",
        "extra",
        "wrong_error",
        "wrong_contract",
        "wrong_hash",
    ],
)
def test_bad_manifests(tmp_path, monkeypatch, change):
    p, m, i = fixture(tmp_path, monkeypatch)
    if change == "unknown":
        i["case"] = "V19-N06"
    if change == "limit":
        i["max_deliveries"] = 2
    if change == "duplicate":
        m["requests"].append(copy.deepcopy(i))
    if change == "extra":
        i["allow_retry"] = True
    if change == "wrong_error":
        i["error_code"] = "unknown"
    if change == "wrong_contract":
        m["contract"] = "v5"
    if change == "wrong_hash":
        i["source_snapshot_digest"] = "x"
    p.write_text(json.dumps(m))
    assert r.registration("a" * 64) is None


def test_source_strict_scope_and_failed_only():
    owner, run, source = [uuid.uuid4() for _ in range(3)]
    question = r.CASES["V19-N02"]["question"]
    payload = {"question": question}
    row = {
        "status": "failed",
        "provider_http": 200,
        "owner_id": owner,
        "run_id": run,
        "body_key": "key",
        "question": question,
        "contract_version": r.VERSION,
        "error_code": r.ERRORS["V19-N02"],
        "request_digest": "a" * 64,
        "source_snapshot": {"payload": payload},
    }
    c = MagicMock()
    c.execute.return_value.mappings.return_value.first.return_value = row
    binding = r.verify_source(c, source, owner, run, "key", question, payload, "a" * 64)
    assert binding["source_snapshot_digest"] == payload_digest(row["source_snapshot"])
    for key, value in [
        ("status", "unknown"),
        ("provider_http", None),
        ("owner_id", uuid.uuid4()),
        ("body_key", "other"),
        ("request_digest", "b" * 64),
        ("error_code", "other"),
    ]:
        original = row[key]
        row[key] = value
        with pytest.raises(HTTPException):
            r.verify_source(c, source, owner, run, "key", question, payload, "a" * 64)
        row[key] = original
    row["source_snapshot"]["schema_repair"] = {"case": "V19-N02"}
    with pytest.raises(HTTPException):
        r.verify_source(c, source, owner, run, "key", question, payload, "a" * 64)


def test_source_lock_and_once_guard():
    c = MagicMock()
    snapshot = {"payload": {"question": "test"}}
    permit = {
        "source_attempt_id": str(uuid.uuid4()),
        "source_snapshot_digest": payload_digest(snapshot),
        "source_request_digest": "a" * 64,
    }
    c.execute.return_value.mappings.return_value.first.return_value = {
        "status": "failed", "source_snapshot": snapshot, "request_digest": "a" * 64
    }
    r.lock_source(c, permit)
    assert "FOR UPDATE" in str(c.execute.call_args[0][0])
    c.execute.return_value.first.return_value = None
    r.ensure_unused(c, permit)
    c.execute.return_value.first.return_value = (uuid.uuid4(),)
    with pytest.raises(HTTPException):
        r.ensure_unused(c, permit)


def test_manifest_binding_exact(tmp_path, monkeypatch):
    p, m, i = fixture(tmp_path, monkeypatch)
    payload = {"question": "test"}
    i["payload_digest"] = payload_digest(payload)
    p.write_text(json.dumps(m))
    binding = {
        k: i[k]
        for k in (
            "source_attempt_id",
            "source_snapshot_digest",
            "source_request_digest",
            "case",
            "error_code",
            "max_deliveries",
        )
    }
    sources = {"payload": payload, "schema_repair_source": binding}
    assert r.bound_registration(
        i["owner_id"], i["run_id"], i["body_key"], "a" * 64, sources
    )
    assert not r.bound_registration(
        str(uuid.uuid4()), i["run_id"], i["body_key"], "a" * 64, sources
    )
    sources["payload"] = {"question": "changed"}
    assert not r.bound_registration(
        i["owner_id"], i["run_id"], i["body_key"], "a" * 64, sources
    )
