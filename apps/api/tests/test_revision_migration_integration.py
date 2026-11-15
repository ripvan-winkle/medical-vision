"""Create and drop only uniquely named databases on the explicitly isolated PG."""

import json
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from medical_vision_api.manage import apply_migrations
from medical_vision_api.revision_schema import validate_revision_schema

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


@pytest.fixture
def isolated_database():
    value = os.environ.get("VISION_V03_INTEGRATION_URL")
    if not value:
        pytest.skip("requires explicitly isolated PG on 15435")
    url = make_url(value)
    assert (url.host, url.port, url.database) == ("127.0.0.1", 15435, "vision_app")
    name = "vision_v06_test_" + uuid.uuid4().hex[:12]
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
    engine = create_engine(url.set(database=name))
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.exec_driver_sql(f'DROP DATABASE "{name}" WITH (FORCE)')
        admin.dispose()


def apply(conn, end=6, fail_after=None):
    if end == 6:
        statements = [
            s.strip()
            for s in (MIGRATIONS / "005_review_revisions.sql").read_text().split(";")
            if s.strip()
        ]
        target = statements[fail_after - 1] if fail_after else None

        def fail(connection, cursor, statement, parameters, context, executemany):
            if target and statement.strip() == target:
                raise RuntimeError("injected migration failure")

        event.listen(conn, "before_cursor_execute", fail)
        try:
            apply_migrations(conn, MIGRATIONS)
        finally:
            event.remove(conn, "before_cursor_execute", fail)
        return
    n = 0
    for file in sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql")):
        if int(file.name[:3]) > end:
            break
        for statement in file.read_text().split(";"):
            if statement.strip():
                if file.name.startswith("005_"):
                    n += 1
                    if n == fail_after:
                        raise RuntimeError("injected migration failure")
                conn.execute(text(statement))
        if file.name.startswith("005_"):
            validate_revision_schema(conn)


def test_empty_migration_and_repeat(isolated_database):
    for _ in range(2):
        with isolated_database.begin() as conn:
            apply(conn)
            assert conn.execute(
                text(
                    "SELECT array_agg(version ORDER BY version) FROM vision_schema_version"
                )
            ).scalar_one() == [1, 2, 3, 4, 5, 6]


def test_upgrade_004_preserves_existing_data(isolated_database):
    engine = isolated_database
    with engine.begin() as conn:
        apply(conn, 4)
        user, image, record, run, operation = [uuid.uuid4() for _ in range(5)]
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role) VALUES (:id,'synthetic','user')"
            ),
            {"id": user},
        )
        conn.execute(
            text(
                "INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,'upload','synthetic','unknown','a','b',1,1,1,'synthetic')"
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
                "INSERT INTO vision_research_evidence(run_id,input_sha256,saved_sha256,model_version,preprocessing_version,is_synthetic,items) VALUES(:run,'a','b','test','test',true,'[]')"
            ),
            {"run": run},
        )
        conn.execute(
            text(
                "INSERT INTO vision_review_drafts(run_id,owner_id,record_id,base_token,revision,content,expires_at) VALUES(:run,:owner,:record,'base',1,'{}',now()+interval '1 day')"
            ),
            {"run": run, "owner": user, "record": record},
        )
        conn.execute(
            text(
                "INSERT INTO vision_review_operations(run_id,owner_id,operation_id,fingerprint,outcome,revision) VALUES(:run,:owner,:op,'hash','applied',1)"
            ),
            {"run": run, "owner": user, "op": operation},
        )
    tables = (
        "vision_users",
        "vision_image_inputs",
        "vision_image_records",
        "vision_research_runs",
        "vision_research_evidence",
        "vision_review_operations",
    )

    def snapshot(conn):
        values = {
            table: conn.execute(
                text(f"SELECT row_to_json(t)::text FROM {table} t")
            ).scalar_one()
            for table in tables
        }
        values["draft"] = conn.execute(
            text(
                "SELECT json_build_object('run',run_id,'owner',owner_id,'record',record_id,'base',base_token,'revision',revision,'content',content,'updated',updated_at,'expires',expires_at)::text FROM vision_review_drafts"
            )
        ).scalar_one()
        return json.dumps(values, sort_keys=True)

    with engine.connect() as conn:
        before = snapshot(conn)
    for _ in range(2):
        with engine.begin() as conn:
            apply(conn)
            assert snapshot(conn) == before
            assert (
                conn.execute(text("SELECT count(*) FROM vision_revisions")).scalar_one()
                == 0
            )


@pytest.mark.parametrize("step", [1, 3, 5, 7, 8])
@pytest.mark.parametrize("old_database", [False, True])
def test_005_injected_failures_roll_back(isolated_database, step, old_database):
    if old_database:
        with isolated_database.begin() as conn:
            apply(conn, 4)
    with pytest.raises(RuntimeError), isolated_database.begin() as conn:
        apply(conn, fail_after=step)
    with isolated_database.connect() as conn:
        assert (
            conn.execute(
                text("SELECT to_regclass('public.vision_revisions')")
            ).scalar_one()
            is None
        )
        if old_database:
            assert conn.execute(
                text(
                    "SELECT array_agg(version ORDER BY version) FROM vision_schema_version"
                )
            ).scalar_one() == [1, 2, 3, 4]
        else:
            assert (
                conn.execute(
                    text("SELECT to_regclass('public.vision_schema_version')")
                ).scalar_one()
                is None
            )
    with isolated_database.begin() as conn:
        apply(conn)


@pytest.mark.parametrize("defect", ["column", "index", "constraint"])
def test_wrong_named_structure_rejected(isolated_database, defect):
    with isolated_database.begin() as conn:
        apply(conn, 4)
        if defect == "column":
            conn.execute(
                text(
                    "ALTER TABLE vision_review_drafts ADD COLUMN base_revision_id text"
                )
            )
        elif defect == "index":
            conn.execute(
                text(
                    "CREATE INDEX vision_revisions_owner_run_number_idx ON vision_review_drafts(owner_id)"
                )
            )
        else:
            conn.execute(text("CREATE TABLE vision_revisions(id uuid PRIMARY KEY)"))
    with (
        pytest.raises((RuntimeError, SQLAlchemyError)),
        isolated_database.begin() as conn,
    ):
        apply(conn)
    with isolated_database.connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM vision_schema_version WHERE version=5")
            ).scalar_one()
            == 0
        )


@pytest.mark.parametrize(
    "defect",
    [
        "constraint",
        "index",
        "default",
        "rule",
        "rule_event",
        "rule_condition",
        "check_fk",
        "parent_fk",
        "misplaced_constraint",
        "misplaced_matching_fk",
    ],
)
def test_existing_005_damage_is_not_silently_repaired(isolated_database, defect):
    statements = {
        "constraint": "ALTER TABLE vision_revisions DROP CONSTRAINT vision_revisions_run_number_key",
        "index": "DROP INDEX vision_revisions_owner_run_number_idx",
        "default": "ALTER TABLE vision_revisions ALTER COLUMN saved_at DROP DEFAULT",
        "rule": "DROP RULE vision_revision_no_update ON vision_revisions",
        "rule_event": "CREATE OR REPLACE RULE vision_revision_no_update AS ON DELETE TO vision_revisions DO INSTEAD NOTHING",
        "rule_condition": "CREATE OR REPLACE RULE vision_revision_no_update AS ON UPDATE TO vision_revisions WHERE (OLD.number > 1) DO INSTEAD NOTHING",
        "check_fk": "ALTER TABLE vision_revision_checks DROP CONSTRAINT vision_revision_checks_revision_fkey, ADD CONSTRAINT vision_revision_checks_revision_fkey FOREIGN KEY (revision_id) REFERENCES vision_revisions(id)",
        "parent_fk": "ALTER TABLE vision_revisions DROP CONSTRAINT vision_revisions_parent_fkey, ADD CONSTRAINT vision_revisions_parent_fkey FOREIGN KEY (parent_id) REFERENCES vision_revisions(id)",
        "misplaced_constraint": "ALTER TABLE vision_revision_checks DROP CONSTRAINT vision_revision_checks_revision_fkey",
        "misplaced_matching_fk": "ALTER TABLE vision_revisions DROP CONSTRAINT vision_revisions_run_id_fkey",
    }
    with isolated_database.begin() as conn:
        apply(conn)
        if defect in ("rule_event", "rule_condition"):
            conn.execute(
                text("DROP RULE vision_revision_no_update ON vision_revisions")
            )
        conn.execute(text(statements[defect]))
        if defect == "misplaced_constraint":
            conn.execute(
                text(
                    "ALTER TABLE vision_revision_operations ADD CONSTRAINT vision_revision_checks_revision_fkey FOREIGN KEY (run_id) REFERENCES vision_research_runs(id)"
                )
            )
        if defect == "misplaced_matching_fk":
            conn.execute(
                text(
                    "ALTER TABLE vision_revision_operations ADD CONSTRAINT vision_revisions_run_id_fkey FOREIGN KEY (run_id) REFERENCES vision_research_runs(id)"
                )
            )
    with pytest.raises(RuntimeError), isolated_database.begin() as conn:
        apply(conn)


@pytest.mark.parametrize(
    "defect", ["check_fk", "parent_fk", "rule_event", "rule_condition"]
)
def test_wrong_fk_or_rule_fails_before_commit_and_rolls_back(isolated_database, defect):
    with isolated_database.begin() as conn:
        apply(conn, 4)
    changes = {
        "check_fk": [
            "ALTER TABLE vision_revision_checks DROP CONSTRAINT vision_revision_checks_revision_fkey",
            "ALTER TABLE vision_revision_checks ADD CONSTRAINT vision_revision_checks_revision_fkey FOREIGN KEY (revision_id) REFERENCES vision_revisions(id)",
        ],
        "parent_fk": [
            "ALTER TABLE vision_revisions DROP CONSTRAINT vision_revisions_parent_fkey",
            "ALTER TABLE vision_revisions ADD CONSTRAINT vision_revisions_parent_fkey FOREIGN KEY (parent_id) REFERENCES vision_revisions(id)",
        ],
        "rule_event": [
            "DROP RULE vision_revision_no_update ON vision_revisions",
            "CREATE RULE vision_revision_no_update AS ON DELETE TO vision_revisions DO INSTEAD NOTHING",
        ],
        "rule_condition": [
            "DROP RULE vision_revision_no_update ON vision_revisions",
            "CREATE RULE vision_revision_no_update AS ON UPDATE TO vision_revisions WHERE (OLD.number > 1) DO INSTEAD NOTHING",
        ],
    }

    def corrupt(conn, cursor, statement, parameters, execution_context, executemany):
        if (
            statement.strip()
            == "INSERT INTO vision_schema_version VALUES (5) ON CONFLICT DO NOTHING"
        ):
            for sql in changes[defect]:
                conn.exec_driver_sql(sql)

    with pytest.raises(RuntimeError), isolated_database.begin() as conn:
        event.listen(conn, "after_cursor_execute", corrupt)
        try:
            apply(conn)
        finally:
            event.remove(conn, "after_cursor_execute", corrupt)
    with isolated_database.connect() as conn:
        assert (
            conn.execute(
                text("SELECT to_regclass('public.vision_revisions')")
            ).scalar_one()
            is None
        )
        assert conn.execute(
            text(
                "SELECT array_agg(version ORDER BY version) FROM vision_schema_version"
            )
        ).scalar_one() == [1, 2, 3, 4]


def test_006_rollback_repeat_and_corrupt_structure(isolated_database):
    with isolated_database.begin() as conn:
        apply(conn, 5)

    def fail(conn, cursor, statement, parameters, context, executemany):
        if (
            statement.strip()
            == "INSERT INTO vision_schema_version VALUES (6) ON CONFLICT DO NOTHING"
        ):
            raise RuntimeError("synthetic 006 failure")

    with pytest.raises(RuntimeError), isolated_database.begin() as conn:
        event.listen(conn, "before_cursor_execute", fail)
        try:
            apply(conn)
        finally:
            event.remove(conn, "before_cursor_execute", fail)
    with isolated_database.connect() as conn:
        assert (
            conn.execute(
                text("SELECT to_regclass('public.vision_check_runtime')")
            ).scalar_one()
            is None
        )
        assert conn.execute(
            text(
                "SELECT array_agg(version ORDER BY version) FROM vision_schema_version"
            )
        ).scalar_one() == [1, 2, 3, 4, 5]
    for _ in range(2):
        with isolated_database.begin() as conn:
            apply(conn)
    with isolated_database.begin() as conn:
        conn.execute(text("ALTER TABLE vision_check_runtime DROP COLUMN hard_deadline"))
    with pytest.raises(RuntimeError), isolated_database.begin() as conn:
        apply(conn)


def test_006_backfills_005_attempt_head_without_changing_revision(isolated_database):
    user, image, record, run, revision, attempt = [uuid.uuid4() for _ in range(6)]
    with isolated_database.begin() as conn:
        apply(conn, 5)
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role) VALUES(:id,'old005','user')"
            ),
            {"id": user},
        )
        conn.execute(
            text(
                "INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,'upload','synthetic','unknown','a','b',1,1,1,'old005')"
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
                "INSERT INTO vision_revisions(id,run_id,record_id,owner_id,number,source_digest,content_digest,normalization_version,content,source_snapshot) VALUES(:id,:run,:record,:owner,1,'source','content','test','{}','{}')"
            ),
            {"id": revision, "run": run, "record": record, "owner": user},
        )
        conn.execute(
            text(
                "INSERT INTO vision_revision_checks(id,run_id,revision_id,attempt,content_digest,source_digest,rule_version,status) VALUES(:id,:run,:revision,1,'content','source','test','queued')"
            ),
            {"id": attempt, "run": run, "revision": revision},
        )
        before = conn.execute(
            text("SELECT row_to_json(r)::text FROM vision_revisions r WHERE id=:id"),
            {"id": revision},
        ).scalar_one()
    for _ in range(2):
        with isolated_database.begin() as conn:
            apply(conn)
            assert (
                conn.execute(
                    text(
                        "SELECT attempt_id FROM vision_check_heads WHERE revision_id=:id"
                    ),
                    {"id": revision},
                ).scalar_one()
                == attempt
            )
            assert (
                conn.execute(
                    text(
                        "SELECT row_to_json(r)::text FROM vision_revisions r WHERE id=:id"
                    ),
                    {"id": revision},
                ).scalar_one()
                == before
            )
