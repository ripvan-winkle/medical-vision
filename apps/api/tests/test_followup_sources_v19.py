"""Read-only local source assembly; no DB, inference, or network required."""

import uuid
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from medical_vision_api import followups
from medical_vision_api.run_contract import evidence_items
from medical_vision_api.sample_provenance import REGISTERED_SAMPLE_HASHES


def snapshot(score=0):
    return {
        "evidence": evidence_items([score, None, .3, .4, .5]),
        "model_version": "fixture", "source_kind": "sample", "is_synthetic": False,
        "input_sha256": REGISTERED_SAMPLE_HASHES["sample-1"][1],
    }


@pytest.fixture
def api(monkeypatch):
    app = FastAPI()
    app.include_router(followups.router)
    conn = SimpleNamespace()
    app.state.engine = SimpleNamespace(connect=lambda: nullcontext(conn))
    owner, run, revision = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    monkeypatch.setattr(followups, "current", lambda request: {"id": owner})
    def owned(c, r, o):
        assert c is conn
        if r != run or o != owner:
            raise HTTPException(404, "not owned")
    monkeypatch.setattr(followups, "owned_record", owned)
    monkeypatch.setattr(followups, "owned_base", lambda *args: (None, "original"))
    monkeypatch.setattr(followups, "source_snapshot", lambda *args: snapshot())
    def execute(stmt, params):
        row = {"id": revision, "number": 1, "content_digest": "content", "source_digest": "source", "source_snapshot": snapshot(.987)} if params == {"id": revision, "run": run, "owner": owner} else None
        return SimpleNamespace(mappings=lambda: SimpleNamespace(first=lambda: row))
    conn.execute = execute
    return TestClient(app), run, revision


def test_machine_and_revision_sources_are_distinct(api):
    client, run, revision = api
    root = f"/api/research-runs/{run}/followup-sources"
    first = client.get(root + "/E1", params={"body_key": "machine:original"})
    assert first.status_code == 200
    data = first.json()
    assert data["evidence"]["score"] == 0
    assert data["sample"]["data"]["source_labels"][0]["name"] == "Pleural_Thickening"
    assert data["knowledge"]["entries"][0]["knowledge_id"] == "K1"
    assert data["knowledge"]["catalog_sha256"]
    old = client.get(root + "/E1", params={"base": str(revision), "body_key": f"revision:{revision}:content:source"})
    assert old.status_code == 200
    assert old.json()["evidence"]["score"] == .987
    assert old.json()["label"] == "已保存版本 v1"
    missing = client.get(root + "/E2", params={"body_key": "machine:original"})
    assert missing.json()["evidence"]["score"] is None


def test_ownership_body_identity_and_reference_fail_closed(api):
    client, run, _ = api
    url = f"/api/research-runs/{run}/followup-sources/E1"
    assert client.get(url, params={"body_key": "other"}).status_code == 409
    assert client.get(url).status_code == 409
    assert client.get(url, params={"base": str(uuid.uuid4()), "body_key": "x"}).status_code == 404
    assert client.get(url.replace(str(run), str(uuid.uuid4())), params={"body_key": "machine:original"}).status_code == 404
    assert client.get(url[:-2] + "E99", params={"body_key": "machine:original"}).status_code == 404


@pytest.mark.parametrize("kind,synthetic,hash_value", [("upload", False, REGISTERED_SAMPLE_HASHES["sample-1"][1]), ("sample", True, REGISTERED_SAMPLE_HASHES["sample-1"][1]), ("sample", False, "unknown")])
def test_never_borrows_labels_from_another_sample(kind, synthetic, hash_value):
    source = snapshot()
    source.update(source_kind=kind, is_synthetic=synthetic, input_sha256=hash_value)
    scope = {"key": "machine:x", "label": "原稿", "evidence": source["evidence"], "model": "fixture", "source_snapshot": source}
    assert followups.source_bundle(scope, "E1")["sample"] == {"status": "unavailable", "data": None}


@pytest.mark.parametrize("status", ["no_match", "read_failed"])
def test_knowledge_failures_keep_evidence_and_sample(monkeypatch, status):
    source = snapshot()
    scope = {"key": "machine:x", "label": "原稿", "evidence": source["evidence"], "model": "fixture", "source_snapshot": source}
    monkeypatch.setattr(followups, "retrieve_by_label", lambda label: {"status": status, "entries": []})
    result = followups.source_bundle(scope, "E1")
    assert result["knowledge"]["status"] == status
    assert result["evidence"]["score"] == 0
    assert result["sample"]["status"] == "matched"
