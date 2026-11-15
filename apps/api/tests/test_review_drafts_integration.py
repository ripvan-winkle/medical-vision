"""Opt-in isolated PG verification for review drafts."""

import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import text
from test_v04_recovery_integration import stage

pytest_plugins = ("test_v04_recovery_integration",)


def body(base, revision=0, note=""):
    return {
        "base": base,
        "expected_revision": revision,
        "items": {
            f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
            for i in range(1, 6)
        },
        "note": note,
    }


def completed(ctx):
    _, record = stage(ctx)
    response = ctx["a"].post(f"/api/image-records/{record}/run")
    assert response.status_code == 200
    run = response.json()["id"]
    assert ctx["a"].get(f"/api/research-runs/{run}").json()["status"] == "succeeded"
    return run


def test_draft_cas_receipts_isolation_and_expiration(context):
    ctx = context
    run = completed(ctx)
    prefix = f"/api/research-runs/{run}"
    result = ctx["a"].get(prefix + "/draft")
    assert result.status_code == 200 and result.json()["draft"] is None
    data = body(result.json()["base"], note="合成备注")
    data["items"]["E1"] = {"text": "人工修改", "opinion": "存疑", "reason": ""}
    op = str(uuid.uuid4())
    assert ctx["a"].get(prefix + "/draft-operations/" + op).status_code == 404
    first = ctx["a"].put(prefix + "/draft", json=data, headers={"Idempotency-Key": op})
    assert first.status_code == 200 and first.json()["outcome"] == "applied"
    revision = first.json()["revision"]
    assert revision > 0
    assert (
        ctx["a"]
        .put(prefix + "/draft", json=data, headers={"Idempotency-Key": op})
        .json()
        == first.json()
    )
    assert ctx["a"].get(prefix + "/draft-operations/" + op).json() == first.json()
    assert (
        ctx["a"]
        .put(
            prefix + "/draft",
            json={**data, "note": "变更"},
            headers={"Idempotency-Key": op},
        )
        .status_code
        == 409
    )
    restored = ctx["a"].get(prefix + "/draft").json()["draft"]
    assert (
        restored["revision"] == revision
        and restored["content"]["items"]["E1"]["reason"] == ""
    )
    assert restored["content"]["items"]["E1"]["text"] == "人工修改"
    assert (
        "evidence" not in restored["content"] and "originals" not in restored["content"]
    )
    unchanged = ctx["a"].put(
        prefix + "/draft",
        json={**data, "expected_revision": revision},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert unchanged.json() == {"outcome": "unchanged", "revision": revision}
    assert (
        ctx["a"].get(prefix + "/draft").json()["draft"]["expires_at"]
        == restored["expires_at"]
    )
    conflict_op = str(uuid.uuid4())
    conflict = ctx["a"].put(
        prefix + "/draft",
        json={**data, "note": "旧基准"},
        headers={"Idempotency-Key": conflict_op},
    )
    assert conflict.status_code == 409 and conflict.json() == {
        "outcome": "conflict",
        "revision": revision,
    }
    assert (
        ctx["a"].get(prefix + "/draft-operations/" + conflict_op).json()
        == conflict.json()
    )
    for other in (ctx["b"], ctx["admin"]):
        assert other.get(prefix + "/draft").status_code == 404
        assert other.get(prefix + "/draft-operations/" + op).status_code == 404
        assert (
            other.put(
                prefix + "/draft",
                json=data,
                headers={"Idempotency-Key": str(uuid.uuid4())},
            ).status_code
            == 404
        )
    with ctx["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_review_drafts SET expires_at=now()-interval '1 second' WHERE run_id=:id"
            ),
            {"id": uuid.UUID(run)},
        )
        conn.execute(
            text(
                "UPDATE vision_review_operations SET created_at=now()-interval '31 days' WHERE run_id=:id"
            ),
            {"id": uuid.UUID(run)},
        )
    assert ctx["a"].get(prefix + "/draft").json()["draft"] is None
    assert ctx["a"].get(prefix + "/draft-operations/" + op).status_code == 404
    assert ctx["a"].get(prefix).json()["evidence"] is not None


def test_concurrent_draft_writes_one_winner_and_same_key_replays(context):
    ctx = context
    run = completed(ctx)
    prefix = f"/api/research-runs/{run}/draft"
    base = ctx["a"].get(prefix).json()["base"]
    requests = [
        (str(uuid.uuid4()), body(base, note="A")),
        (str(uuid.uuid4()), body(base, note="B")),
    ]

    def write(args):
        key, payload = args
        return ctx["a"].put(prefix, json=payload, headers={"Idempotency-Key": key})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(write, requests))
    assert sorted(x.status_code for x in results) == [200, 409]
    assert {x.json()["outcome"] for x in results} == {"applied", "conflict"}
    assert all(
        write(args).json() == result.json()
        for args, result in zip(requests, results, strict=True)
    )
    assert ctx["a"].get(prefix).json()["draft"]["revision"] > 0


def test_new_empty_draft_does_not_create_or_extend_and_new_original_needs_explicit_adoption(
    context,
):
    ctx = context
    run = completed(ctx)
    prefix = f"/api/research-runs/{run}/draft"
    base = ctx["a"].get(prefix).json()["base"]
    empty = body(base)
    result = ctx["a"].put(
        prefix, json=empty, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
    assert result.json() == {"outcome": "unchanged", "revision": 0}
    assert ctx["a"].get(prefix).json()["draft"] is None
    data = body(base, note="待保留")
    saved = (
        ctx["a"]
        .put(prefix, json=data, headers={"Idempotency-Key": str(uuid.uuid4())})
        .json()
    )
    revision = saved["revision"]
    assert saved["outcome"] == "applied" and revision > 0
    with ctx["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_research_stages SET result=jsonb_set(result,'{items,0,text}',to_jsonb(CAST(:value AS text))) WHERE run_id=:id AND name='explanation'"
            ),
            {"id": uuid.UUID(run), "value": "新合成原稿"},
        )
    newer = ctx["a"].get(prefix).json()
    assert newer["base"] != base and newer["draft"]["base_token"] == base
    old = {**data, "expected_revision": revision}
    assert (
        ctx["a"]
        .put(prefix, json=old, headers={"Idempotency-Key": str(uuid.uuid4())})
        .status_code
        == 409
    )
    updated = {**old, "base": newer["base"]}
    assert (
        ctx["a"]
        .put(prefix, json=updated, headers={"Idempotency-Key": str(uuid.uuid4())})
        .status_code
        == 409
    )
    explicit = {**updated, "adopt_base": True}
    adopted = (
        ctx["a"]
        .put(prefix, json=explicit, headers={"Idempotency-Key": str(uuid.uuid4())})
        .json()
    )
    assert adopted["outcome"] == "applied" and adopted["revision"] > revision
    assert ctx["a"].get(prefix).json()["draft"]["content"]["note"] == "待保留"


def test_expired_revision_cannot_overwrite_new_draft_aba(context):
    ctx = context
    run = completed(ctx)
    prefix = f"/api/research-runs/{run}/draft"
    base = ctx["a"].get(prefix).json()["base"]
    original = body(base, note="旧标签")
    first = (
        ctx["a"]
        .put(prefix, json=original, headers={"Idempotency-Key": str(uuid.uuid4())})
        .json()
    )
    with ctx["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_review_drafts SET expires_at=now()-interval '1 second' WHERE run_id=:id"
            ),
            {"id": uuid.UUID(run)},
        )
    assert ctx["a"].get(prefix).json()["draft"] is None
    newer = (
        ctx["a"]
        .put(
            prefix,
            json=body(base, note="新草稿"),
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        .json()
    )
    assert newer["revision"] > first["revision"]
    stale = {**original, "expected_revision": first["revision"]}
    assert (
        ctx["a"]
        .put(prefix, json=stale, headers={"Idempotency-Key": str(uuid.uuid4())})
        .status_code
        == 409
    )
    assert ctx["a"].get(prefix).json()["draft"]["content"]["note"] == "新草稿"


def test_receipt_replay_stays_available_if_original_later_becomes_unavailable(context):
    ctx = context
    run = completed(ctx)
    prefix = f"/api/research-runs/{run}"
    base = ctx["a"].get(prefix + "/draft").json()["base"]
    payload = body(base, note="先前草稿")
    operation = str(uuid.uuid4())
    first = ctx["a"].put(
        prefix + "/draft", json=payload, headers={"Idempotency-Key": operation}
    )
    assert first.status_code == 200
    with ctx["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_research_stages SET status='failed' WHERE run_id=:id AND name='explanation'"
            ),
            {"id": uuid.UUID(run)},
        )
    assert (
        ctx["a"].get(prefix + "/draft-operations/" + operation).json() == first.json()
    )
    assert (
        ctx["a"]
        .put(prefix + "/draft", json=payload, headers={"Idempotency-Key": operation})
        .json()
        == first.json()
    )
    assert (
        ctx["a"]
        .put(
            prefix + "/draft",
            json=payload,
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        .status_code
        == 409
    )


def test_periodic_cleanup_only_removes_expired_draft_and_receipts(context):
    from medical_vision_api.review_drafts import cleanup_expired

    ctx = context
    run = completed(ctx)
    prefix = f"/api/research-runs/{run}"
    before = ctx["a"].get(prefix).json()["evidence"]
    base = ctx["a"].get(prefix + "/draft").json()["base"]
    operation = str(uuid.uuid4())
    assert (
        ctx["a"]
        .put(
            prefix + "/draft",
            json=body(base, note="合成"),
            headers={"Idempotency-Key": operation},
        )
        .status_code
        == 200
    )
    with ctx["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_review_drafts SET expires_at=now()-interval '1 second' WHERE run_id=:id"
            ),
            {"id": uuid.UUID(run)},
        )
        conn.execute(
            text(
                "UPDATE vision_review_operations SET created_at=now()-interval '31 days' WHERE run_id=:id"
            ),
            {"id": uuid.UUID(run)},
        )
    cleanup_expired(ctx["engine"])
    assert ctx["a"].get(prefix + "/draft").json()["draft"] is None
    assert ctx["a"].get(prefix + "/draft-operations/" + operation).status_code == 404
    assert ctx["a"].get(prefix).json()["evidence"] == before


def test_draft_and_receipt_write_rollback_together_and_original_key_can_retry(context):
    from sqlalchemy import event
    from sqlalchemy.exc import SQLAlchemyError

    ctx = context
    run = completed(ctx)
    prefix = f"/api/research-runs/{run}"
    base = ctx["a"].get(prefix + "/draft").json()["base"]
    payload = body(base, note="需要持久化")
    operation = str(uuid.uuid4())
    engine = ctx["a"].app.state.engine

    def fail_receipt(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO vision_review_operations"):
            raise SQLAlchemyError("injected receipt failure")

    event.listen(engine, "before_cursor_execute", fail_receipt)
    try:
        assert (
            ctx["a"]
            .put(
                prefix + "/draft", json=payload, headers={"Idempotency-Key": operation}
            )
            .status_code
            == 503
        )
    finally:
        event.remove(engine, "before_cursor_execute", fail_receipt)
    assert ctx["a"].get(prefix + "/draft").json()["draft"] is None
    assert ctx["a"].get(prefix + "/draft-operations/" + operation).status_code == 404
    assert (
        ctx["a"]
        .put(prefix + "/draft", json=payload, headers={"Idempotency-Key": operation})
        .json()["outcome"]
        == "applied"
    )
    assert (
        ctx["a"].get(prefix + "/draft").json()["draft"]["content"]["note"]
        == "需要持久化"
    )
