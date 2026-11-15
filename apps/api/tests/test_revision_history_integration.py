"""Owner-isolated history, stable pagination and safe draft discard."""

import base64
import copy
import json
import uuid

from sqlalchemy import text
from test_revision_save_integration import counts, post, setup

pytest_plugins = ("test_v04_recovery_integration",)


def tamper_cursor(cursor):
    payload, signature = cursor.split(".")
    value = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    if value["kind"] == "history":
        value["after"] -= 1
    else:
        value["after"][1] = str(uuid.UUID(int=0))
    altered = base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")
    return altered + "." + signature


def test_history_frozen_upper_bound_detail_and_authorization(context):
    root, body = setup(context)
    run = uuid.UUID(root.rsplit("/", 1)[-1])
    before = len(context["calls"])
    versions = []
    for i in range(22):
        body["note"] = f"synthetic {i}"
        response = post(context["a"], root, body)
        assert response.status_code == 201
        versions.append(response.json()["revision"]["id"])
        body["base_revision_id"] = versions[-1]
    first = context["a"].get(root + "/revisions").json()
    assert [x["number"] for x in first["items"]] == list(range(22, 2, -1))
    assert (
        context["a"]
        .get(
            root + "/revisions", params={"cursor": tamper_cursor(first["next_cursor"])}
        )
        .status_code
        == 400
    )
    body["note"] = "new during pagination"
    assert post(context["a"], root, body).status_code == 201
    count_before_read = counts(context, str(run))
    second = (
        context["a"]
        .get(root + "/revisions", params={"cursor": first["next_cursor"]})
        .json()
    )
    assert [x["number"] for x in second["items"]] == [2, 1]
    detail = context["a"].get(root + "/revisions/" + versions[0])
    assert detail.status_code == 200
    assert (
        detail.json()["content"]["note"] == "synthetic 0"
        and not detail.json()["revision"]["is_latest"]
    )
    assert (
        len(detail.json()["source"]["evidence"]) == 5
        and detail.json()["check"]["status"] == "queued"
    )
    assert (
        context["a"].get(root + "/revisions", params={"cursor": "invalid"}).status_code
        == 400
    )
    assert len(context["calls"]) == before
    assert counts(context, str(run)) == count_before_read
    other_root, _ = setup(context)
    assert (
        context["a"]
        .get(other_root + "/revisions", params={"cursor": first["next_cursor"]})
        .status_code
        == 400
    )
    for client in (context["b"], context["admin"]):
        assert client.get(root + "/revisions").status_code == 404
        assert client.get(root + "/revisions/" + versions[0]).status_code == 404
        assert (
            client.get(
                root + "/revisions", params={"cursor": first["next_cursor"]}
            ).status_code
            == 404
        )
    with context["engine"].connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM vision_research_runs WHERE id=:run"),
                {"run": run},
            ).scalar_one()
            == 1
        )


def test_records_cursor_tie_insertion_update_and_legacy_page(context):
    root, body = setup(context)
    run = uuid.UUID(root.rsplit("/", 1)[-1])
    with context["engine"].begin() as conn:
        owner, record = conn.execute(
            text("SELECT owner_id,record_id FROM vision_research_runs WHERE id=:id"),
            {"id": run},
        ).one()
        for _ in range(24):
            image, rid = uuid.uuid4(), uuid.uuid4()
            conn.execute(
                text(
                    "INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,'upload','synthetic','unknown','a','b',1,1,1,:key)"
                ),
                {"id": image, "owner": owner, "key": str(image)},
            )
            conn.execute(
                text(
                    "INSERT INTO vision_image_records(id,owner_id,input_id,created_at) VALUES(:id,:owner,:input,'2020-01-01 UTC')"
                ),
                {"id": rid, "owner": owner, "input": image},
            )
        conn.execute(
            text(
                "UPDATE vision_image_records SET created_at='2020-01-01 UTC' WHERE id=:id"
            ),
            {"id": record},
        )
    first = context["a"].get("/api/image-records?cursor=").json()
    ids = [x["id"] for x in first["items"]]
    assert len(ids) == 20 and first["next_cursor"]
    assert (
        context["a"]
        .get(
            "/api/image-records", params={"cursor": tamper_cursor(first["next_cursor"])}
        )
        .status_code
        == 400
    )
    body["note"] = "formal"
    assert post(context["a"], root, body).status_code == 201
    with context["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_image_records SET updated_at=clock_timestamp() WHERE id=:id"
            ),
            {"id": record},
        )
        new_image, new_record = uuid.uuid4(), uuid.uuid4()
        conn.execute(
            text(
                "INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,'upload','new','unknown','a','b',1,1,1,:key)"
            ),
            {"id": new_image, "owner": owner, "key": str(new_image)},
        )
        conn.execute(
            text(
                "INSERT INTO vision_image_records(id,owner_id,input_id) VALUES(:id,:owner,:input)"
            ),
            {"id": new_record, "owner": owner, "input": new_image},
        )
    second = (
        context["a"]
        .get("/api/image-records", params={"cursor": first["next_cursor"]})
        .json()
    )
    assert len(second["items"]) == 5 and not set(ids).intersection(
        x["id"] for x in second["items"]
    )
    assert str(new_record) not in ids + [x["id"] for x in second["items"]]
    refreshed = context["a"].get("/api/image-records?cursor=").json()
    assert refreshed["items"][0]["id"] == str(new_record)
    refreshed2 = (
        context["a"]
        .get("/api/image-records", params={"cursor": refreshed["next_cursor"]})
        .json()
    )
    projected = next(
        x for x in refreshed["items"] + refreshed2["items"] if x["id"] == str(record)
    )
    assert (
        projected["run_status"] == "succeeded"
        and projected["latest_revision"]["number"] == 1
    )
    assert (
        context["b"]
        .get("/api/image-records", params={"cursor": first["next_cursor"]})
        .status_code
        == 400
    )
    assert context["a"].get("/api/image-records?cursor=invalid").status_code == 400
    assert context["a"].get("/api/image-records?cursor=&page=1").status_code == 400
    assert context["a"].get("/api/image-records?page=1").status_code == 200


def test_discard_cas_preserves_other_tab_and_owner_isolation(context):
    root, body = setup(context)
    base = body["source_digest"]
    draft = {
        "base": base,
        "expected_revision": 0,
        "items": copy.deepcopy(body["items"]),
        "note": "first",
    }
    saved = (
        context["a"]
        .put(
            root + "/draft", json=draft, headers={"Idempotency-Key": str(uuid.uuid4())}
        )
        .json()
    )
    discard = {
        "base": base,
        "base_revision_id": None,
        "expected_revision": saved["revision"],
    }
    newer = {**draft, "expected_revision": saved["revision"], "note": "other tab"}
    assert (
        context["a"]
        .put(
            root + "/draft", json=newer, headers={"Idempotency-Key": str(uuid.uuid4())}
        )
        .status_code
        == 200
    )
    assert context["a"].post(root + "/draft/discard", json=discard).status_code == 409
    latest = context["a"].get(root + "/draft").json()["draft"]
    assert latest["content"]["note"] == "other tab"
    for client in (context["b"], context["admin"]):
        assert (
            client.post(
                root + "/draft/discard",
                json={**discard, "expected_revision": latest["revision"]},
            ).status_code
            == 404
        )
    assert (
        context["a"]
        .post(
            root + "/draft/discard",
            json={**discard, "expected_revision": latest["revision"]},
        )
        .status_code
        == 200
    )
    assert context["a"].get(root + "/draft").json()["draft"] is None
