"""C01-C06: isolated PostgreSQL checks use synthetic Runs and local rules only."""

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import SQLAlchemyError
from test_revision_save_integration import post, setup

from medical_vision_api.config import Settings
from medical_vision_api.main import create_app
from medical_vision_api.revision_checks import (
    check_work,
    claim,
    complete,
    fencing_transaction,
    recover_expired,
    renew,
)

pytest_plugins = ("test_v04_recovery_integration",)


def created(context):
    with context["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_revision_checks SET status='interrupted' WHERE status IN ('queued','running')"
            )
        )
    root, body = setup(context)
    body["note"] = "synthetic revision"
    result = post(context["a"], root, body)
    assert result.status_code == 201
    return root, body, result.json()


def state(client, root, revision):
    response = client.get(f"{root}/revisions/{revision}/check")
    assert response.status_code == 200
    return response.json()["check"]


def retry(client, root, revision, attempt, key):
    return client.post(
        f"{root}/revisions/{revision}/check-attempts",
        json={"expected_attempt_id": attempt},
        headers={"Idempotency-Key": key},
    )


def test_c01_two_claimants_and_local_rule_completion(context):
    root, _, receipt = created(context)
    revision = receipt["revision"]["id"]
    calls = len(context["calls"])
    run_id = uuid.UUID(root.rsplit("/", 1)[-1])
    with context["engine"].connect() as conn:
        run_attempts = conn.execute(
            text("SELECT count(*) FROM vision_research_attempts WHERE run_id=:run"),
            {"run": run_id},
        ).scalar_one()
    with ThreadPoolExecutor(max_workers=2) as pool:
        work = list(pool.map(lambda _: claim(context["engine"]), range(2)))
    assert sum(item is not None for item in work) == 1
    task = next(item for item in work if item)
    assert state(context["a"], root, revision)["status"] == "running"
    assert renew(context["engine"], task)
    assert complete(context["engine"], task, issues=check_work(context["engine"], task))
    check = state(context["a"], root, revision)
    assert check["status"] == "completed" and isinstance(
        check["result"]["issues"], list
    )
    assert len(context["calls"]) == calls
    with context["engine"].connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM vision_research_attempts WHERE run_id=:run"),
                {"run": run_id},
            ).scalar_one()
            == run_attempts
        )


def test_c02_database_clock_expiry_recovery_and_old_token(context):
    root, _, receipt = created(context)
    revision = receipt["revision"]["id"]
    task = claim(context["engine"])
    assert task and renew(context["engine"], task)
    recover_expired(context["engine"])
    assert state(context["a"], root, revision)["status"] == "running"
    with context["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_check_runtime SET lease_until=clock_timestamp() WHERE attempt_id=:id"
            ),
            {"id": task["id"]},
        )
    assert not renew(context["engine"], task)
    with ThreadPoolExecutor(max_workers=2) as pool:
        completion = pool.submit(complete, context["engine"], task, issues=[])
        recovery = pool.submit(recover_expired, context["engine"])
        assert not completion.result()
        recovery.result()
    assert state(context["a"], root, revision)["status"] == "interrupted"
    assert not complete(context["engine"], task, issues=[])


def test_recovery_skips_locked_renewal_and_keeps_new_lease(context):
    root, _, receipt = created(context)
    task = claim(context["engine"])
    assert task
    engine = context["engine"].execution_options(isolation_level="REPEATABLE READ")
    with fencing_transaction(engine) as conn:
        assert (
            conn.execute(text("SHOW transaction_isolation")).scalar_one()
            == "read committed"
        )
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_check_runtime SET lease_until=clock_timestamp()+interval '0.3 seconds' WHERE attempt_id=:id"
            ),
            {"id": task["id"]},
        )
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            conn.execute(
                text("SELECT id FROM vision_revision_checks WHERE id=:id FOR UPDATE"),
                {"id": task["id"]},
            )
            assert conn.execute(
                text(
                    "SELECT lease_until>clock_timestamp() FROM vision_check_runtime WHERE attempt_id=:id"
                ),
                {"id": task["id"]},
            ).scalar_one()
            conn.execute(
                text(
                    "UPDATE vision_check_runtime SET lease_until=clock_timestamp()+interval '10 seconds' WHERE attempt_id=:id"
                ),
                {"id": task["id"]},
            )
            conn.execute(text("SELECT pg_sleep(0.4)"))
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(recover_expired, engine).result(timeout=3)
            transaction.commit()
        finally:
            if transaction.is_active:
                transaction.rollback()
    assert state(context["a"], root, receipt["revision"]["id"])["status"] == "running"
    with engine.connect() as conn:
        assert conn.execute(
            text(
                "SELECT lease_until>clock_timestamp() FROM vision_check_runtime WHERE attempt_id=:id"
            ),
            {"id": task["id"]},
        ).scalar_one()


def test_completion_waiting_on_attempt_lock_rechecks_expired_lease(context):
    root, _, receipt = created(context)
    task = claim(context["engine"])
    assert task
    engine = context["engine"]
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_check_runtime SET lease_until=clock_timestamp()+interval '0.3 seconds' WHERE attempt_id=:id"
            ),
            {"id": task["id"]},
        )
    started = threading.Event()

    def observe(conn, cursor, statement, parameters, execution_context, executemany):
        if statement.startswith("SELECT id FROM vision_revision_checks WHERE id="):
            started.set()

    with engine.connect() as conn:
        transaction = conn.begin()
        conn.execute(
            text("SELECT id FROM vision_revision_checks WHERE id=:id FOR UPDATE"),
            {"id": task["id"]},
        )
        event.listen(engine, "before_cursor_execute", observe)
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(complete, engine, task, issues=[])
                assert started.wait(2)
                conn.execute(text("SELECT pg_sleep(0.4)"))
                assert not future.done()
                transaction.commit()
                assert not future.result(timeout=3)
        finally:
            event.remove(engine, "before_cursor_execute", observe)
            if transaction.is_active:
                transaction.rollback()
    recover_expired(engine)
    assert (
        state(context["a"], root, receipt["revision"]["id"])["status"] == "interrupted"
    )


def test_fence_rejects_wrong_token_revision_hash_and_rule(context):
    root, _, receipt = created(context)
    revision = receipt["revision"]["id"]
    task = claim(context["engine"])
    assert task
    for key, value in (
        ("token", uuid.uuid4()),
        ("revision", uuid.uuid4()),
        ("content", "bad"),
        ("source", "bad"),
        ("rule", "other"),
    ):
        forged = {**task, key: value}
        assert not renew(context["engine"], forged)
        assert not complete(context["engine"], forged, issues=[])
    assert state(context["a"], root, revision)["status"] == "running"
    assert complete(context["engine"], task, issues=[])


def test_claim_rejects_a_mismatched_revision_binding(context):
    root, _, receipt = created(context)
    revision = receipt["revision"]["id"]
    with context["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_revision_checks SET source_digest='invalid' WHERE revision_id=:id"
            ),
            {"id": uuid.UUID(revision)},
        )
    assert claim(context["engine"]) is None
    with context["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_revision_checks SET created_at=clock_timestamp()-interval '61 seconds' WHERE revision_id=:id"
            ),
            {"id": uuid.UUID(revision)},
        )
    recover_expired(context["engine"])
    assert state(context["a"], root, revision)["status"] == "interrupted"


def test_c03_c04_retry_keys_compete_and_old_attempt_is_fenced(context):
    root, _, receipt = created(context)
    revision = receipt["revision"]["id"]
    task = claim(context["engine"])
    assert task and complete(context["engine"], task, error="synthetic_failure")
    attempt = str(task["id"])
    key = str(uuid.uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda _: retry(context["a"], root, revision, attempt, key), range(2)
            )
        )
    assert [r.status_code for r in responses] == [202, 202] and responses[
        0
    ].json() == responses[1].json()
    assert (
        retry(context["a"], root, revision, str(uuid.uuid4()), key).status_code == 409
    )
    check = state(context["a"], root, revision)
    assert (
        check["id"] == responses[0].json()["attempt_id"] and check["status"] == "queued"
    )
    task2 = claim(context["engine"])
    assert task2 and complete(context["engine"], task2, error="synthetic_failure")
    keys = [str(uuid.uuid4()), str(uuid.uuid4())]
    with ThreadPoolExecutor(max_workers=2) as pool:
        competing = list(
            pool.map(
                lambda k: retry(context["a"], root, revision, str(task2["id"]), k), keys
            )
        )
    assert sorted(r.status_code for r in competing) == [202, 409]
    task3 = claim(context["engine"])
    assert task3 and complete(context["engine"], task3, issues=[])
    assert not complete(context["engine"], task2, issues=[])
    assert state(context["a"], root, revision)["id"] == str(task3["id"])
    assert context["a"].get(root + "/check-operations/" + key).json()[
        "attempt_id"
    ] == str(task2["id"])
    for other in (context["b"], context["admin"]):
        assert other.get(f"{root}/revisions/{revision}/check").status_code == 404
        assert other.get(root + "/check-operations/" + key).status_code == 404
        assert (
            retry(
                other, root, revision, str(task3["id"]), str(uuid.uuid4())
            ).status_code
            == 404
        )


def test_c05_older_revision_can_finish_without_changing_latest(context):
    root, body, first = created(context)
    task1 = claim(context["engine"])
    assert task1
    body["base_revision_id"] = first["revision"]["id"]
    body["note"] = "second"
    second = post(context["a"], root, body)
    assert second.status_code == 201
    with pytest.raises(SQLAlchemyError), context["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_check_heads SET attempt_id=:attempt WHERE revision_id=:revision"
            ),
            {
                "attempt": uuid.UUID(second.json()["initial_check"]["attempt_id"]),
                "revision": uuid.UUID(first["revision"]["id"]),
            },
        )
    assert complete(context["engine"], task1, issues=[])
    assert state(context["a"], root, first["revision"]["id"])["status"] == "completed"
    assert (
        state(context["a"], root, second.json()["revision"]["id"])["status"] == "queued"
    )
    assert (
        retry(
            context["a"],
            root,
            first["revision"]["id"],
            str(task1["id"]),
            str(uuid.uuid4()),
        ).status_code
        == 409
    )


def test_c06_queue_and_hard_deadline_recover_without_losing_revision(context):
    root, _, receipt = created(context)
    revision = receipt["revision"]["id"]
    with context["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_revision_checks SET created_at=clock_timestamp()-interval '61 seconds' WHERE revision_id=:id"
            ),
            {"id": uuid.UUID(revision)},
        )
    recover_expired(context["engine"])
    expired = state(context["a"], root, revision)
    assert expired["status"] == "interrupted"
    assert (
        retry(
            context["a"], root, revision, expired["id"], str(uuid.uuid4())
        ).status_code
        == 202
    )
    task = claim(context["engine"])
    assert task
    with context["engine"].begin() as conn:
        conn.execute(
            text(
                "UPDATE vision_check_runtime SET hard_deadline=clock_timestamp() WHERE attempt_id=:id"
            ),
            {"id": task["id"]},
        )
    recover_expired(context["engine"])
    assert state(context["a"], root, revision)["status"] == "interrupted"
    assert context["a"].get(root + "/revision-head").json()["latest"]["id"] == revision


def test_normal_app_consumer_processes_committed_queue(context):
    root, _, receipt = created(context)
    revision = receipt["revision"]["id"]
    calls = len(context["calls"])
    url = context["engine"].url.render_as_string(hide_password=False)
    with TestClient(create_app(Settings(url))) as _client:
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            status = state(context["a"], root, revision)
            if status["status"] == "completed":
                break
            time.sleep(0.1)
        assert status["status"] == "completed"
    assert len(context["calls"]) == calls
