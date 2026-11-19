"""Exercise record search and cross-Run destinations on disposable PG15641."""

import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text
from test_records_v17 import ORIGIN, context, key, login  # noqa: F401

RECORDS = "/api/image-records"


def list_ids(client, params):
    ids, cursor = [], ""
    while cursor is not None:
        response = client.get(RECORDS, params={**params, "cursor": cursor})
        assert response.status_code == 200, response.text
        value = response.json()
        ids.extend(item["id"] for item in value["items"])
        cursor = value["next_cursor"]
    assert len(set(ids)) == len(ids) == value["matched_count"]
    return ids, value


def record(client, record_id, **params):
    result = client.get(RECORDS, params={"q": record_id, **params}).json()
    assert result["matched_count"] == 1
    return result["items"][0]


def test_search_paginates_literal_names_and_ids_and_recounts_after_changes(context):  # noqa: F811
    a, accounts, app, engine = context
    run = a.get(f"/api/research-runs/{accounts['a']['runs'][0]}").json()
    record_id = run["record_id"]
    with engine.begin() as conn:
        owner, input_id = conn.execute(text(
            "SELECT owner_id,input_id FROM vision_image_records WHERE id=:id"
        ), {"id": record_id}).one()
        conn.execute(text("""
            WITH inputs AS (
                INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,
                    input_sha256,saved_sha256,width,height,bytes,storage_key)
                SELECT gen_random_uuid(),owner_id,'upload','记录原名',view_evidence,
                    input_sha256,saved_sha256,width,height,bytes,replace(gen_random_uuid()::text,'-','')
                    FROM vision_image_inputs CROSS JOIN generate_series(1,92) WHERE id=:input
                RETURNING id
            )
            INSERT INTO vision_image_records(id,owner_id,input_id,display_name,archived,created_at,updated_at)
            SELECT gen_random_uuid(),:owner,id,
                CASE WHEN row=1 THEN '同名 ReView X Case' ELSE '同名 ReView %_ Case' END,
                row>46,'2026-02-04T00:00:00Z','2026-02-05T00:00:00Z'
            FROM (SELECT id,row_number() OVER (ORDER BY id) AS row FROM inputs) numbered
        """), {"input": input_id, "owner": owner})

    filters = {
        "analysis": "unrun", "review": "unsaved", "source": "upload", "start": "2026-02-04",
        "end": "2026-02-04", "from": "2026-02-04T00:00:00Z", "until": "2026-02-05T00:00:00Z",
        "zone": "UTC", "sort": "saved_desc",
    }
    for mode, expected in (("active", 45), ("archived", 46)):
        ids, last = list_ids(a, {**filters, "q": "  同名 rEvIeW %_ ", "mode": mode})
        assert ids == sorted(ids, reverse=True) and len(ids) == expected
        assert last["page"] == 3 and last["counts"] == {"active": 106, "archived": 106}
    first = a.get(RECORDS, params={**filters, "q": "%_"}).json()
    assert first["matched_count"] == 45
    active = first["items"][0]
    assert a.get(RECORDS, params={**filters, "q": "ReViEw", "cursor": first["next_cursor"]}).status_code == 400
    assert a.get(RECORDS, params={**filters, "q": "%_", "mode": "archived", "cursor": first["next_cursor"]}).status_code == 400
    assert record(a, active["id"][:8].upper())["id"] == active["id"]
    assert record(a, active["id"].upper())["id"] == active["id"]
    assert a.get(RECORDS, params={"q": active["id"][:7]}).json()["matched_count"] == 0
    assert a.get(RECORDS, params={"q": "记录原名"}).json()["matched_count"] == 0
    assert a.get(RECORDS, params={"q": "a" * 81}).status_code == 400
    assert a.get(RECORDS, params={"q": "x\u0000y"}).status_code == 400
    assert a.get(RECORDS, params={"page": 1, "q": "%"}).status_code == 400

    b = TestClient(app, headers=ORIGIN)
    login(b, accounts["b"])
    assert b.get(RECORDS, params={"q": "同名"}).json()["matched_count"] == 0
    assert b.get(RECORDS, params={"q": active["id"]}).json()["matched_count"] == 0
    assert b.get(RECORDS, params={**filters, "q": "%_", "cursor": first["next_cursor"]}).status_code == 400

    organization = f"{RECORDS}/{active['id']}/organization"
    renamed = a.put(organization, json={"expected_version": active["metadata_version"], "display_name": "仅此一条 Z_"}).json()
    assert renamed["outcome"] == "applied"
    assert record(a, active["id"][:8])["display_name"] == "仅此一条 Z_"
    assert a.get(RECORDS, params={**filters, "q": "%_", "cursor": first["next_cursor"]}).status_code == 409
    archived = a.put(organization, json={"expected_version": renamed["metadata_version"], "archived": True}).json()
    last_removed = a.get(RECORDS, params={"q": "仅此一条"}).json()
    assert last_removed["matched_count"] == 0 and last_removed["counts"] == {"active": 105, "archived": 107}
    assert record(a, active["id"], mode="archived")["archived"] is True
    a.put(organization, json={"expected_version": archived["metadata_version"], "archived": False}).raise_for_status()
    assert record(a, active["id"])["archived"] is False
    restored = a.get(RECORDS, params={"q": "仅此一条"}).json()
    assert restored["matched_count"] == 1 and restored["counts"] == {"active": 106, "archived": 106}


def test_latest_saved_ignores_run_order_and_reads_are_private(context, monkeypatch):  # noqa: F811
    a, accounts, app, engine = context
    a_data = accounts["a"]
    old_run = a_data["runs"][0]
    new_run = a_data["second_run"]
    second_image = a_data["runs"][1]
    record_id = a.get(f"/api/research-runs/{old_run}").json()["record_id"]
    second_record = a.get(f"/api/research-runs/{second_image}").json()["record_id"]
    old_version = str(uuid.uuid4())
    second_version = a_data["second_revisions"][-1]
    fallback = f"/api/research-runs/{old_run}/revisions/{old_version}"

    with engine.begin() as conn:
        conn.execute(text("UPDATE vision_image_records SET display_name='同名回看' WHERE id IN (:first,:second)"), {
            "first": record_id, "second": second_record,
        })
        conn.execute(text("""
            WITH saved AS (
                INSERT INTO vision_revisions(id,run_id,record_id,owner_id,number,parent_id,
                    source_digest,content_digest,normalization_version,content,source_snapshot,saved_at)
                SELECT :new_id,run_id,record_id,owner_id,number+1,id,source_digest,content_digest,
                    normalization_version,content,source_snapshot,'2035-01-03T00:00:00Z'
                FROM vision_revisions WHERE id=:parent_id
                RETURNING id,run_id,content_digest,source_digest
            ), checked AS (
                INSERT INTO vision_revision_checks(id,run_id,revision_id,attempt,content_digest,source_digest,rule_version,status)
                SELECT gen_random_uuid(),run_id,id,1,content_digest,source_digest,'reference-score-check-v1','queued'
                FROM saved RETURNING id,revision_id
            )
            INSERT INTO vision_check_heads(revision_id,attempt_id) SELECT revision_id,id FROM checked
        """), {"new_id": old_version, "parent_id": a_data["revisions"][-1]})
    cross_run = record(a, record_id)
    assert cross_run["latest_revision"]["id"] == second_version
    assert cross_run["latest_saved_revision"] == {
        "id": old_version, "number": 3, "run_id": old_run, "run_number": 1,
        "saved_at": "2035-01-03T00:00:00Z",
    }
    assert cross_run["run_id"] == new_run
    assert cross_run["updated_at"] == cross_run["latest_revision"]["saved_at"]
    with engine.begin() as conn:
        never_saved = str(uuid.uuid4())
        conn.execute(text("""
            INSERT INTO vision_research_runs(id,record_id,owner_id,status,run_number)
            SELECT :id,id,owner_id,'failed',3 FROM vision_image_records WHERE id=:record
        """), {"id": never_saved, "record": record_id})

    def counts():
        names = ("vision_research_runs", "vision_review_drafts", "vision_revisions", "vision_revision_checks")
        with engine.connect() as conn:
            return [conn.execute(text(f"SELECT count(*) FROM {name}")).scalar_one() for name in names]

    before = counts()
    rows = a.get(RECORDS, params={"q": "同名回看", "sort": "saved_desc"}).json()["items"]
    assert [item["id"] for item in rows] == [record_id, second_record]
    for sort, expected in (("created_desc", [second_record, record_id]), ("updated_desc", [record_id, second_record])):
        ordered = a.get(RECORDS, params={"q": "同名回看", "sort": sort}).json()["items"]
        assert [item["id"] for item in ordered] == expected
    assert rows[0]["run_id"] == never_saved and rows[0]["run_status"] == "failed"
    assert rows[0]["latest_revision"] is None and rows[0]["review_status"] == "unsaved"
    assert rows[0]["latest_saved_revision"]["id"] == old_version
    assert rows[1]["run_id"] == second_image and rows[1]["latest_saved_revision"] is None
    saved = a.get(fallback).json()
    check = a.get(fallback + "/check").json()
    assert saved["revision"]["id"] == old_version and check["check"]["id"]

    thumb = f"{RECORDS}/{record_id}/thumbnail"
    second_thumb = f"{RECORDS}/{second_record}/thumbnail"
    first_image, next_image = a.get(thumb), a.get(second_thumb)
    assert first_image.status_code == next_image.status_code == 200
    assert first_image.content != next_image.content
    assert "no-store" in first_image.headers["cache-control"]
    assert a.get(RECORDS, params={"analysis": "unrun"}).json()["items"][0]["run_id"] is None

    b = TestClient(app, headers=ORIGIN)
    assert b.get(thumb).status_code == 401
    login(b, accounts["b"])
    assert all(b.get(path).status_code == 404 for path in (thumb, fallback, f"/api/research-runs/{old_run}"))

    from medical_vision_api import image_routes

    real_path = image_routes.private_file
    with engine.connect() as conn:
        missing_key = conn.execute(text("""
            SELECT i.storage_key FROM vision_image_inputs i JOIN vision_image_records r ON r.input_id=i.id
            WHERE r.id=:id
        """), {"id": second_record}).scalar_one()
    monkeypatch.setattr(image_routes, "private_file", lambda name: Path("/nonexistent-v30-fixture.png") if name == missing_key else real_path(name))
    assert a.get(second_thumb).status_code == 404
    assert a.get(thumb).status_code == 200
    assert a.get(fallback).json() == saved and a.get(fallback + "/check").json() == check
    assert counts() == before
    organization = f"{RECORDS}/{record_id}/organization"
    changed = a.put(organization, json={
        "expected_version": rows[0]["metadata_version"], "display_name": "同名研究已整理", "archived": True,
    })
    assert changed.status_code == 200
    archived = record(a, record_id, mode="archived")
    assert archived["latest_saved_revision"] == rows[0]["latest_saved_revision"]
