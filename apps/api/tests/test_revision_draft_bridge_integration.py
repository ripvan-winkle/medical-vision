"""Synthetic normal API journey for formal saves and draft base compatibility."""

import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text
from test_revision_migration_integration import apply
from test_revision_save_integration import post, setup

from medical_vision_api.config import Settings
from medical_vision_api.identity import digest
from medical_vision_api.main import create_app
from medical_vision_api.run_contract import evidence_items

pytest_plugins = ("test_v04_recovery_integration", "test_revision_migration_integration")


def test_latest_read_and_draft_base_explicit_adoption(context):
    client = context["a"]
    root, payload = setup(context)
    original = {
        "base": payload["source_digest"],
        "expected_revision": 0,
        "items": payload["items"],
        "note": "old draft",
    }
    old_key = str(uuid.uuid4())
    saved = client.put(
        root + "/draft", json=original, headers={"Idempotency-Key": old_key}
    )
    assert saved.status_code == 200
    original_draft = client.get(root + "/draft").json()["draft"]
    assert original_draft["base_revision_id"] is None
    payload["note"] = "formal v1"
    formal = post(client, root, payload)
    assert formal.status_code == 201
    head = client.get(root + "/revision-head").json()
    revision = formal.json()["revision"]["id"]
    assert head["latest"]["id"] == revision
    assert head["content"]["note"] == "formal v1" and head["check_status"] == "queued"
    assert client.get(root + "/draft").json()["draft"] == original_draft
    assert (
        client.put(
            root + "/draft", json=original, headers={"Idempotency-Key": old_key}
        ).json()
        == saved.json()
    )
    newer = {
        **original,
        "expected_revision": saved.json()["revision"],
        "base_revision_id": revision,
    }
    refused = client.put(
        root + "/draft", json=newer, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
    assert refused.status_code == 409
    assert client.get(root + "/draft").json()["draft"] == original_draft
    accepted = client.put(
        root + "/draft",
        json={**newer, "adopt_revision": True},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert accepted.status_code == 200
    adopted = client.get(root + "/draft").json()["draft"]
    assert (
        adopted["base_revision_id"] == revision
        and adopted["content"]["note"] == "old draft"
    )
    stale = client.put(
        root + "/draft",
        json={**original, "expected_revision": adopted["revision"]},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert stale.status_code == 409
    assert client.get(root + "/draft").json()["draft"] == adopted
    for other in (context["b"], context["admin"]):
        assert other.get(root + "/revision-head").status_code == 404


def test_legacy_004_draft_remains_available_without_005(isolated_database, monkeypatch):
    monkeypatch.delenv("VISION_IMAGE_ROOT", raising=False)
    user, image, record, run = [uuid.uuid4() for _ in range(4)]
    evidence = evidence_items([0.1] * 5)
    original = [{**item, "text": "合成原稿"} for item in evidence]
    with isolated_database.begin() as conn:
        apply(conn, 4)
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role) VALUES(:id,'legacy','user')"
            ),
            {"id": user},
        )
        conn.execute(
            text(
                "INSERT INTO vision_sessions(token_hash,user_id,expires_at) VALUES(:token,:owner,now()+interval '1 day')"
            ),
            {"token": digest("synthetic"), "owner": user},
        )
        conn.execute(
            text(
                "INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,'upload','test','unknown','a','b',1,1,1,'test')"
            ),
            {"id": image, "owner": user},
        )
        conn.execute(
            text(
                "INSERT INTO vision_image_records(id,owner_id,input_id) VALUES(:id,:owner,:input)"
            ),
            {"id": record, "owner": user, "input": image},
        )
        conn.execute(
            text(
                "INSERT INTO vision_research_runs(id,record_id,owner_id,status) VALUES(:id,:record,:owner,'succeeded')"
            ),
            {"id": run, "record": record, "owner": user},
        )
        conn.execute(
            text(
                "INSERT INTO vision_research_evidence(run_id,input_sha256,saved_sha256,model_version,preprocessing_version,is_synthetic,items) VALUES(:id,'a','b','test','test',true,CAST(:items AS jsonb))"
            ),
            {"id": run, "items": json.dumps(evidence, ensure_ascii=False)},
        )
        conn.execute(
            text(
                "INSERT INTO vision_research_stages(run_id,name,position,status,result) VALUES(:id,'explanation',1,'succeeded',CAST(:result AS jsonb))"
            ),
            {"id": run, "result": json.dumps({"items": original}, ensure_ascii=False)},
        )
    with TestClient(
        create_app(
            Settings(isolated_database.url.render_as_string(hide_password=False))
        ),
        headers={"Origin": "http://127.0.0.1:15173"},
    ) as client:
        client.cookies.set("vision_session", "synthetic")
        root = f"/api/research-runs/{run}"
        draft = client.get(root + "/draft")
        assert draft.status_code == 200
        body = {
            "base": draft.json()["base"],
            "expected_revision": 0,
            "items": {
                f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
                for i in range(1, 6)
            },
            "note": "legacy draft",
        }
        assert (
            client.put(
                root + "/draft",
                json=body,
                headers={"Idempotency-Key": str(uuid.uuid4())},
            ).status_code
            == 200
        )
        assert (
            client.get(root + "/draft").json()["draft"]["content"]["note"]
            == "legacy draft"
        )
        assert client.get(root + "/revision-head").status_code == 503


def test_formal_receipt_only_covers_the_matching_synchronized_draft(context):
    client = context["a"]
    root, form = setup(context)
    draft_payload = {
        "base": form["source_digest"],
        "expected_revision": 0,
        "items": form["items"],
        "note": "earlier synchronized note",
    }
    operation = lambda: {"Idempotency-Key": str(uuid.uuid4())}
    response = client.put(root + "/draft", json=draft_payload, headers=operation())
    assert response.status_code == 200
    draft_revision = response.json()["revision"]

    form.update(note="later formal note", covered_draft_revision=draft_revision)
    saved = post(client, root, form)
    assert saved.status_code == 201 and saved.json()["covered_draft_revision"] == draft_revision
    verified = client.get(root + "/draft?include_saved_coverage=true").json()
    assert verified["formal_head_id"] == verified["covered_revision_id"] == saved.json()["revision"]["id"]
    assert verified["saved_draft"]["content"]["note"] == "later formal note"
    assert verified["draft"]["content"]["note"] == "earlier synchronized note"

    draft_payload.update(expected_revision=draft_revision, note="new draft from another tab")
    updated = client.put(root + "/draft", json=draft_payload, headers=operation())
    assert updated.status_code == 200 and updated.json()["revision"] > draft_revision
    fresh = client.get(root + "/draft?include_saved_coverage=true").json()
    assert fresh["covered_revision_id"] is None and "saved_draft" not in fresh
    assert fresh["draft"]["content"]["note"] == draft_payload["note"]
