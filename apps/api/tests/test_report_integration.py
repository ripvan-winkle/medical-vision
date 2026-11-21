"""Report snapshots use only the explicitly isolated synthetic PG fixture."""

import uuid

from sqlalchemy import event, text
from test_revision_save_integration import counts, post, setup

from medical_vision_api.reports import report_content, report_result, report_source
from medical_vision_api.review_drafts import canonical, digest
from medical_vision_api.revision_checks import check_work

pytest_plugins = ("test_v04_recovery_integration",)


def test_new_versions_bind_reviewed_text_and_leave_legacy_checks_readable(context):
    client = context["a"]
    root, body = setup(context)
    run_id = uuid.UUID(root.rsplit("/", 1)[-1])
    with context["engine"].begin() as conn:
        conn.execute(text("""
            UPDATE vision_research_stages
            SET result=jsonb_set(result, '{source}', '"local_rules"')
            WHERE run_id=:run AND name='explanation'
        """), {"run": run_id})
    run = client.get(root).json()
    body["source_digest"] = client.get(root + "/revision-head").json()["source_digest"]
    reading = run["result_reading"]
    target = reading["focus"][0]
    passage = next(i["text"] for i in reading["items"] if i["reference"] == target)
    body["items"][target].update(opinion="存疑", reason="同次证据仍需核对")
    body["reading_digest"] = "0" * 64
    assert post(client, root, body).json()["code"] == "stale_reading"
    body["reading_digest"] = run["reading_digest"]

    def read_saved(receipt):
        version = receipt["revision"]["id"]
        check = receipt["initial_check"]["attempt_id"]
        history = client.get(f"{root}/revisions/{version}").json()
        url = f"{root}/revisions/{version}/report/attempts/{check}/snapshot"
        saved = client.get(url)
        assert saved.status_code == 200
        assert context["b"].get(url).status_code == 404
        assert saved.json()["revision"]["content"] == history["content"]
        return history, saved.json(), url

    first = post(client, root, body)
    assert first.status_code == 201
    v1, first_report, v1_url = read_saved(first.json())
    first_binding = {"text": passage, "origin": "item_reading"}
    assert len(v1["content"]["review_bindings"]) == 5
    assert v1["content"]["review_bindings"][target] == first_binding
    assert v1["content"]["items"][target]["text"] != passage
    assert "review_bindings" not in client.get(root + "/revision-head").json()["content"]
    body["base_revision_id"] = v1["revision"]["id"]
    assert post(client, root, body).json()["outcome"] == "unchanged"
    basis = passage.split("。", 1)[0] + "。"
    rewrite = basis + "请核对 2 份原始材料。"
    body["items"][target]["text"] = rewrite
    second = post(client, root, body)
    assert second.status_code == 201
    v2, second_report, _ = read_saved(second.json())
    assert v2["content"]["review_bindings"][target] == {
        "text": rewrite, "origin": "reviewer", "basis": first_binding,
    }
    assert v2["comparison"]["texts"][target] == passage
    assert client.get(v1_url).json() == first_report
    with context["engine"].connect() as conn:
        work = conn.execute(text("""
            SELECT revision_id AS revision,content_digest AS content,source_digest AS source,rule_version AS rule
            FROM vision_revision_checks WHERE id=:id
        """), {"id": second_report["check"]["id"]}).mappings().one()
    assert any(issue["reference"] == target and issue["code"] == "numeric_text_review"
               for issue in check_work(context["engine"], dict(work)))

    # Install a pre-binding version with the same historical contract as a control.
    legacy = dict(v1["content"])
    legacy.pop("review_bindings")
    legacy_id, check_id = uuid.uuid4(), uuid.uuid4()
    with context["engine"].begin() as conn:
        values = {"legacy": legacy_id, "parent": v2["revision"]["id"],
                  "check": check_id, "content": canonical(legacy), "digest": digest(legacy)}
        conn.execute(text("""
            INSERT INTO vision_revisions(id,run_id,record_id,owner_id,number,parent_id,source_digest,
                content_digest,normalization_version,content,source_snapshot)
            SELECT :legacy,run_id,record_id,owner_id,3,id,source_digest,:digest,normalization_version,
                CAST(:content AS jsonb),source_snapshot FROM vision_revisions WHERE id=:parent
        """), values)
        conn.execute(text("""
            INSERT INTO vision_revision_checks(id,run_id,revision_id,attempt,content_digest,source_digest,rule_version,status)
            SELECT :check,run_id,id,1,content_digest,source_digest,'reference-score-check-v1','queued'
            FROM vision_revisions WHERE id=:legacy
        """), values)
    assert client.get(f"{root}/revisions/{legacy_id}").json()["content"] == legacy
    old_report = client.get(f"{root}/revisions/{legacy_id}/report/attempts/{check_id}/snapshot")
    assert old_report.status_code == 200
    assert old_report.json()["revision"]["content"] == legacy


def test_attempt_selection_binding_isolation_and_read_only(context):
    root, body = setup(context)
    body["note"] = "version one"
    first = post(context["a"], root, body).json()["revision"]["id"]
    body["base_revision_id"] = first
    body["note"] = "version two"
    second = post(context["a"], root, body).json()["revision"]["id"]
    first_root = f"{root}/revisions/{first}/report"
    second_root = f"{root}/revisions/{second}/report"
    initial = context["a"].get(first_root + "/attempts").json()["items"]
    assert len(initial) == 1
    old_id = uuid.UUID(initial[0]["id"])
    new_id = uuid.uuid4()
    with context["engine"].begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_revision_checks(id,run_id,revision_id,attempt,content_digest,source_digest,rule_version,status) SELECT :new,run_id,revision_id,2,content_digest,source_digest,rule_version,'failed' FROM vision_revision_checks WHERE id=:old"
            ),
            {"new": new_id, "old": old_id},
        )
    attempts = context["a"].get(first_root + "/attempts").json()["items"]
    assert [x["attempt"] for x in attempts] == [1, 2]
    before = counts(context, root.rsplit("/", 1)[-1])
    calls = len(context["calls"])
    frozen = context["a"].get(first_root + f"/attempts/{old_id}/snapshot")
    assert frozen.status_code == 200
    data = frozen.json()
    assert data["revision"]["content"]["note"] == "version one"
    assert data["check"]["id"] == str(old_id) and data["check"]["status"] == "queued"
    assert "input_id" not in data["revision"]["source"]
    assert (
        context["a"]
        .get(first_root + f"/attempts/{new_id}/snapshot")
        .json()["check"]["status"]
        == "failed"
    )
    assert (
        context["a"].get(second_root + f"/attempts/{old_id}/snapshot").status_code
        == 404
    )
    assert len(context["calls"]) == calls
    other_root, _ = setup(context)
    assert (
        context["a"].get(f"{other_root}/revisions/{first}/report/attempts").status_code
        == 404
    )
    for client in (context["b"], context["admin"]):
        assert client.get(first_root + "/attempts").status_code == 404
        assert (
            client.get(first_root + f"/attempts/{old_id}/snapshot").status_code == 404
        )
        assert client.get(first_root + f"/attempts/{old_id}/access").status_code == 404
    assert (
        context["a"].get(first_root + f"/attempts/{old_id}/access").json()["authorized"]
        is True
    )
    for state in ("queued", "running", "completed", "failed", "interrupted"):
        with context["engine"].begin() as conn:
            conn.execute(
                text("UPDATE vision_revision_checks SET status=:status WHERE id=:id"),
                {"status": state, "id": old_id},
            )
        assert (
            context["a"]
            .get(first_root + f"/attempts/{old_id}/snapshot")
            .json()["check"]["status"]
            == state
        )
        assert data["check"]["status"] == "queued"
    with context["engine"].begin() as conn:
        conn.execute(
            text("UPDATE vision_revision_checks SET status='completed' WHERE id=:id"),
            {"id": old_id},
        )
        conn.execute(
            text(
                "INSERT INTO vision_check_runtime(attempt_id,execution_token,started_at,lease_until,hard_deadline,finished_at,result) VALUES (:id,:token,now(),now(),now(),now(),CAST(:result AS jsonb))"
            ),
            {
                "id": old_id,
                "token": uuid.uuid4(),
                "result": '{"issues":[{"reference":"E1","code":"numeric_text_review"}]}',
            },
        )
    completed = (
        context["a"].get(first_root + f"/attempts/{old_id}/snapshot").json()["check"]
    )
    assert completed["status"] == "completed" and completed["finishedAt"]
    assert completed["result"]["issues"][0]["code"] == "numeric_text_review"
    assert data["check"]["result"] is None
    assert counts(context, root.rsplit("/", 1)[-1]) == before
    context["a"].cookies.clear()
    assert (
        context["a"].get(first_root + f"/attempts/{old_id}/snapshot").status_code == 401
    )


def test_mismatched_check_digest_rejected_and_no_attempt_is_explicit(context):
    root, body = setup(context)
    body["note"] = "report"
    revision = post(context["a"], root, body).json()["revision"]["id"]
    report = f"{root}/revisions/{revision}/report"
    attempts = context["a"].get(report + "/attempts").json()
    assert attempts["revisionNumber"] == 1
    attempt = attempts["items"][0]["id"]
    with context["engine"].begin() as conn:
        conn.execute(
            text("UPDATE vision_revision_checks SET source_digest='bad' WHERE id=:id"),
            {"id": uuid.UUID(attempt)},
        )
    assert context["a"].get(report + f"/attempts/{attempt}/snapshot").status_code == 409
    assert context["a"].get(report + f"/attempts/{attempt}/access").status_code == 409
    with context["engine"].begin() as conn:
        conn.execute(
            text("DELETE FROM vision_check_heads WHERE revision_id=:id"),
            {"id": uuid.UUID(revision)},
        )
        conn.execute(
            text("DELETE FROM vision_check_runtime WHERE attempt_id=:id"),
            {"id": uuid.UUID(attempt)},
        )
        conn.execute(
            text("DELETE FROM vision_revision_checks WHERE id=:id"),
            {"id": uuid.UUID(attempt)},
        )
    assert context["a"].get(report + "/attempts").json() == {"items": []}


def test_report_image_is_attempt_bound_owned_and_missing_does_not_remove_report(
    context,
):
    root, body = setup(context)
    body["note"] = "image binding"
    revision = post(context["a"], root, body).json()["revision"]["id"]
    report = f"{root}/revisions/{revision}/report"
    attempt = context["a"].get(report + "/attempts").json()["items"][0]["id"]
    image_path = report + f"/attempts/{attempt}/image"
    snapshot_path = report + f"/attempts/{attempt}/snapshot"
    record = context["a"].get(root).json()["record_id"]
    original = context["a"].get(f"/api/image-records/{record}/image")
    response = context["a"].get(image_path)
    assert response.status_code == 200 and response.content == original.content
    assert "no-store" in response.headers["cache-control"]
    for other in (context["b"], context["admin"]):
        assert other.get(image_path).status_code == 404
    assert (
        context["a"].get(report + f"/attempts/{uuid.uuid4()}/image").status_code == 404
    )
    with context["engine"].begin() as conn:
        key = conn.execute(
            text(
                "SELECT i.storage_key FROM vision_image_records r JOIN vision_image_inputs i ON i.id=r.input_id WHERE r.id=:id"
            ),
            {"id": uuid.UUID(record)},
        ).scalar_one()
    image = context["tmp"] / (key + ".png")
    data = image.read_bytes()
    image.unlink()
    try:
        assert context["a"].get(image_path).status_code == 410
        assert context["a"].get(snapshot_path).status_code == 200
        image.write_bytes(b"corrupt")
        assert context["a"].get(image_path).status_code == 410
    finally:
        image.write_bytes(data)
    with context["engine"].begin() as conn:
        conn.execute(
            text("UPDATE vision_revision_checks SET source_digest='bad' WHERE id=:id"),
            {"id": uuid.UUID(attempt)},
        )
    assert context["a"].get(image_path).status_code == 409
    context["a"].cookies.clear()
    assert context["a"].get(image_path).status_code == 401


def test_internal_fields_are_excluded_from_nested_projection():
    source = report_source(
        {
            "input_id": "secret",
            "evidence": [{"reference": "E1", "score": 0, "token": "secret"}],
            "explanation": {
                "items": [{"reference": "E1", "text": "text", "path": "secret"}],
                "token": "secret",
            },
        }
    )
    content = report_content(
        {"items": {"E1": {"text": "human", "token": "secret"}}, "draft": "secret"}
    )
    result = report_result(
        {
            "issues": [{"reference": "E1", "code": "code", "path": "secret"}],
            "execution_token": "secret",
        }
    )
    assert "secret" not in str((source, content, result))


def test_report_endpoints_issue_no_mutating_sql(context):
    root, body = setup(context)
    body["note"] = "read-only"
    revision = post(context["a"], root, body).json()["revision"]["id"]
    report = f"{root}/revisions/{revision}/report"
    attempt = context["a"].get(report + "/attempts").json()["items"][0]["id"]
    statements = []

    def capture(conn, cursor, statement, parameters, execution_context, executemany):
        statements.append(statement)

    engine = context["a"].app.state.engine
    event.listen(engine, "before_cursor_execute", capture)
    try:
        assert context["a"].get(report + "/attempts").status_code == 200
        assert (
            context["a"].get(report + f"/attempts/{attempt}/snapshot").status_code
            == 200
        )
        assert (
            context["a"].get(report + f"/attempts/{attempt}/access").status_code == 200
        )
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert statements and all(
        statement.lstrip().upper().startswith("SELECT") for statement in statements
    )


def test_report_saves_the_viewed_reading_and_rejects_a_stale_view(context):
    client = context["a"]
    root, body = setup(context)
    run = client.get(root).json()
    reading = run["result_reading"]
    body["items"]["E4"].update(opinion="存疑", reason="只记录理由")
    stale = post(client, root, {**body, "reading_digest": "0" * 64})
    assert stale.status_code == 409 and stale.json()["code"] == "stale_reading"
    assert client.get(root + "/revisions").json()["items"] == []

    body["reading_digest"] = run["reading_digest"]
    operation = str(uuid.uuid4())
    created = post(client, root, body, operation)
    assert created.status_code == 201
    assert post(client, root, body, operation).json() == created.json()
    revision = created.json()["revision"]["id"]
    attempt = created.json()["initial_check"]["attempt_id"]
    history = f"{root}/revisions/{revision}"
    snapshot = f"{history}/report/attempts/{attempt}/snapshot"
    assert context["b"].get(history).status_code == 404
    assert context["b"].get(snapshot).status_code == 404
    source = client.get(history).json()["source"]
    exported_source = client.get(snapshot).json()["revision"]["source"]
    assert exported_source["result_reading"] == source["result_reading"] == reading
    assert exported_source["result_overview"] == run["result_overview"]

    body["base_revision_id"] = revision
    body["items"]["E4"]["text"] = "本人改写其中一句。"
    second = post(client, root, body)
    assert second.status_code == 201 and second.json()["revision"]["number"] == 2
    assert client.get(snapshot).json()["revision"]["source"] == exported_source
