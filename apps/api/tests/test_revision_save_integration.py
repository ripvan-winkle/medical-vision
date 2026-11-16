"""Synthetic revision tests; the shared fixture requires isolated PG port 15435."""

import copy
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import SQLAlchemyError
from test_review_drafts_integration import completed

pytest_plugins = ("test_v04_recovery_integration",)


def setup(ctx):
    run = completed(ctx)
    root = f"/api/research-runs/{run}"
    head = ctx["a"].get(root + "/revision-head").json()
    return root, {
        "base_revision_id": None,
        "source_digest": head["source_digest"],
        "items": {
            f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
            for i in range(1, 6)
        },
        "note": "",
    }


def post(client, root, data, key=None):
    return client.post(
        root + "/revisions",
        json=data,
        headers={"Idempotency-Key": key or str(uuid.uuid4())},
    )


def test_check_only_failure_can_draft_and_save_but_incomplete_originals_cannot(context):
    root, data = setup(context)
    run = uuid.UUID(root.rsplit("/", 1)[-1])
    with context["engine"].begin() as conn:
        conn.execute(
            text("UPDATE vision_research_runs SET status='failed' WHERE id=:run"),
            {"run": run},
        )
        conn.execute(
            text(
                "UPDATE vision_research_stages SET status='failed',result=NULL WHERE run_id=:run AND name='check'"
            ),
            {"run": run},
        )
    draft = context["a"].get(root + "/draft")
    assert draft.status_code == 200
    data["source_digest"] = draft.json()["base"]
    draft_body = {
        "base": data["source_digest"],
        "expected_revision": 0,
        "items": data["items"],
        "note": "检查失败仍可复核",
    }
    assert (
        context["a"]
        .put(
            root + "/draft",
            json=draft_body,
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        .status_code
        == 200
    )
    assert (
        context["a"].get(root + "/draft").json()["draft"]["content"]["note"]
        == draft_body["note"]
    )
    for other in (context["b"], context["admin"]):
        assert other.get(root + "/draft").status_code == 404
        assert post(other, root, data).status_code == 404
    with context["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_research_stages SET status='failed' WHERE run_id=:run AND name='explanation'"
            ),
            {"run": run},
        )
    data["note"] = "explicit version"
    assert context["a"].get(root + "/draft").status_code == 409
    assert post(context["a"], root, data).status_code == 409
    with context["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_research_stages SET status='succeeded' WHERE run_id=:run AND name='explanation'"
            ),
            {"run": run},
        )
    saved = post(context["a"], root, data)
    assert saved.status_code == 201 and saved.json()["outcome"] == "created"


def counts(ctx, run):
    with ctx["engine"].connect() as conn:
        return tuple(
            conn.execute(
                text(f"SELECT count(*) FROM {table} WHERE run_id=:run"),
                {"run": uuid.UUID(run)},
            ).scalar_one()
            for table in (
                "vision_revisions",
                "vision_revision_checks",
                "vision_revision_operations",
            )
        )


def test_first_explicit_machine_text_is_unchanged(context):
    root, data = setup(context)
    run = context["a"].get(root).json()
    originals = next(s for s in run["stages"] if s["name"] == "explanation")["result"][
        "items"
    ]
    for original in originals:
        data["items"][original["reference"]]["text"] = original["text"]
    result = post(context["a"], root, data)
    assert result.status_code == 200 and result.json() == {
        "outcome": "unchanged",
        "revision": None,
    }
    assert counts(context, root.rsplit("/", 1)[-1]) == (0, 0, 1)


def test_same_key_distinguishes_inherited_from_explicit_equal_text(context):
    root, data = setup(context)
    originals = next(
        s for s in context["a"].get(root).json()["stages"] if s["name"] == "explanation"
    )["result"]["items"]
    key = str(uuid.uuid4())
    assert post(context["a"], root, data, key).json() == {
        "outcome": "unchanged",
        "revision": None,
    }
    explicit = copy.deepcopy(data)
    explicit["items"]["E1"]["text"] = next(
        item["text"] for item in originals if item["reference"] == "E1"
    )
    mismatch = post(context["a"], root, explicit, key)
    assert (
        mismatch.status_code == 409
        and mismatch.json()["code"] == "operation_payload_mismatch"
    )
    assert post(context["a"], root, explicit).json() == {
        "outcome": "unchanged",
        "revision": None,
    }
    assert counts(context, root.rsplit("/", 1)[-1]) == (0, 0, 2)


def test_revision_parent_must_belong_to_same_run(context):
    root1, data1 = setup(context)
    root2, data2 = setup(context)
    data1["note"] = "first"
    data2["note"] = "second"
    first = post(context["a"], root1, data1)
    second = post(context["a"], root2, data2)
    assert first.status_code == second.status_code == 201
    run2 = uuid.UUID(root2.rsplit("/", 1)[-1])
    with pytest.raises(SQLAlchemyError), context["engine"].begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_revisions(id,run_id,record_id,owner_id,number,parent_id,source_digest,content_digest,normalization_version,content,source_snapshot) SELECT :id,run_id,record_id,owner_id,2,:parent,source_digest,content_digest,normalization_version,content,source_snapshot FROM vision_revisions WHERE run_id=:run"
            ),
            {
                "id": uuid.uuid4(),
                "parent": uuid.UUID(first.json()["revision"]["id"]),
                "run": run2,
            },
        )
    assert counts(context, str(run2)) == (1, 1, 1)


@pytest.mark.parametrize("field", ["text", "opinion", "reason", "note", "space"])
def test_individual_content_changes_create_next_version(context, field):
    root, data = setup(context)
    data["items"]["E1"] = {"text": "正文", "opinion": "认可", "reason": "理由"}
    first = post(context["a"], root, data)
    assert first.status_code == 201
    data["base_revision_id"] = first.json()["revision"]["id"]
    if field == "text":
        data["items"]["E1"]["text"] = "其他正文"
    elif field == "opinion":
        data["items"]["E1"]["opinion"] = "不同意"
    elif field == "reason":
        data["items"]["E1"]["reason"] = "其他理由"
    elif field == "note":
        data["note"] = "备注"
    else:
        data["items"]["E1"]["text"] = "正文 "
    second = post(context["a"], root, data)
    assert second.status_code == 201 and second.json()["revision"]["number"] == 2


def test_normalization_snapshots_and_receipts(context):
    ctx = context
    root, data = setup(ctx)
    run = root.rsplit("/", 1)[-1]
    first = post(ctx["a"], root, data)
    assert first.status_code == 200 and first.json() == {
        "outcome": "unchanged",
        "revision": None,
    }
    assert counts(ctx, run) == (0, 0, 1)
    data["items"]["E1"] = {
        "text": "Cafe\u0301\r\ntext",
        "opinion": "存疑",
        "reason": "原因",
    }
    data["note"] = "  "
    key = str(uuid.uuid4())
    created = post(ctx["a"], root, data, key)
    assert (
        created.status_code == 201
        and created.json()["initial_check"]["status"] == "queued"
    )
    assert post(ctx["a"], root, data, key).json() == created.json()
    assert ctx["a"].get(root + "/revision-operations/" + key).json() == {
        "lookup": "resolved",
        "http_status": 201,
        "receipt": created.json(),
    }
    assert ctx["a"].get(root + "/revision-operations/" + str(uuid.uuid4())).json() == {
        "lookup": "unknown"
    }
    altered = copy.deepcopy(data)
    altered["note"] = "different"
    assert (
        post(ctx["a"], root, altered, key).json()["code"]
        == "operation_payload_mismatch"
    )
    same = copy.deepcopy(data)
    same["base_revision_id"] = created.json()["revision"]["id"]
    same["items"]["E1"]["text"] = "Café\ntext"
    same["note"] = ""
    assert post(ctx["a"], root, same).json()["outcome"] == "unchanged"
    same["items"]["E1"]["text"] = None
    assert post(ctx["a"], root, same).json()["outcome"] == "unchanged"
    stale = copy.deepcopy(same)
    stale["base_revision_id"] = None
    assert post(ctx["a"], root, stale).json()["code"] == "stale_base"
    with ctx["engine"].connect() as conn:
        row = (
            conn.execute(
                text(
                    "SELECT content,source_snapshot FROM vision_revisions WHERE run_id=:run"
                ),
                {"run": uuid.UUID(run)},
            )
            .mappings()
            .one()
        )
        assert row["content"]["items"]["E1"]["text"] == "Café\ntext"
        assert len(row["source_snapshot"]["evidence"]) == 5
    for other in (ctx["b"], ctx["admin"]):
        assert other.get(root + "/revision-head").status_code == 404
        assert other.get(root + "/revision-operations/" + key).status_code == 404
        assert post(other, root, data).status_code == 404


@pytest.mark.parametrize("field", ["reason", "empty", "missing", "extra"])
def test_invalid_input_preserves_draft(context, field):
    root, data = setup(context)
    if field == "reason":
        data["items"]["E1"].update(opinion="存疑", reason="  ")
    elif field == "empty":
        data["items"]["E1"]["text"] = "  "
    elif field == "missing":
        del data["items"]["E3"]
    else:
        data["items"]["E6"] = data["items"]["E1"]
    assert post(context["a"], root, data).status_code == 422
    assert counts(context, root.rsplit("/", 1)[-1]) == (0, 0, 0)


def test_parallel_cas_and_same_key(context):
    root, data = setup(context)
    data["note"] = "合成"
    key = str(uuid.uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        same = list(pool.map(lambda _: post(context["a"], root, data, key), range(2)))
    assert [r.status_code for r in same] == [201, 201] and same[0].json() == same[
        1
    ].json()
    base = same[0].json()["revision"]["id"]
    a, b = copy.deepcopy(data), copy.deepcopy(data)
    a.update(base_revision_id=base, note="a")
    b.update(base_revision_id=base, note="b")
    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(lambda x: post(context["a"], root, x), (a, b)))
    assert sorted(r.status_code for r in result) == [201, 409]
    assert counts(context, root.rsplit("/", 1)[-1]) == (2, 2, 3)


def test_draft_preserved_and_replay_survives_source_change(context):
    ctx = context
    root, data = setup(ctx)
    draft = {
        "base": data["source_digest"],
        "expected_revision": 0,
        "items": copy.deepcopy(data["items"]),
        "note": "同步草稿",
    }
    synced = ctx["a"].put(
        root + "/draft", json=draft, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
    assert synced.status_code == 200
    before = ctx["a"].get(root + "/draft").json()["draft"]
    data["note"] = "formal"
    key = str(uuid.uuid4())
    created = post(ctx["a"], root, data, key)
    assert created.status_code == 201
    assert ctx["a"].get(root + "/draft").json()["draft"] == before
    run = uuid.UUID(root.rsplit("/", 1)[-1])
    with ctx["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_research_stages SET result=jsonb_set(result,'{items,0,text}',to_jsonb(CAST(:v AS text))) WHERE run_id=:run AND name='explanation'"
            ),
            {"run": run, "v": "新机器稿"},
        )
        conn.execute(
            text("UPDATE vision_revisions SET content='{}' WHERE run_id=:run"),
            {"run": run},
        )
        assert (
            conn.execute(
                text("SELECT content->>'note' FROM vision_revisions WHERE run_id=:run"),
                {"run": run},
            ).scalar_one()
            == "formal"
        )
    assert post(ctx["a"], root, data, key).json() == created.json()
    new_base = ctx["a"].get(root + "/revision-head").json()["source_digest"]
    newer = {
        **data,
        "base_revision_id": created.json()["revision"]["id"],
        "source_digest": new_base,
    }
    assert post(ctx["a"], root, newer).json()["code"] == "stale_base"
    ctx["b"].cookies.clear()
    assert ctx["b"].get(root + "/revision-head").status_code == 401


@pytest.mark.parametrize(
    "table",
    ["vision_revisions", "vision_revision_checks", "vision_revision_operations"],
)
def test_atomic_write_failure(context, table):
    root, data = setup(context)
    data["note"] = "atomic"
    key = str(uuid.uuid4())
    engine = context["a"].app.state.engine

    def fail(conn, cursor, statement, parameters, execution_context, executemany):
        if statement.startswith("INSERT INTO " + table):
            raise SQLAlchemyError("injected")

    event.listen(engine, "before_cursor_execute", fail)
    try:
        assert post(context["a"], root, data, key).status_code == 503
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    assert counts(context, root.rsplit("/", 1)[-1]) == (0, 0, 0)
    assert post(context["a"], root, data, key).status_code == 201
