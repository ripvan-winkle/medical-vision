"""Fail the migration transaction if 005 names conceal incompatible objects."""

import re

from sqlalchemy import inspect, text


def validate_revision_schema(conn):
    inspector = inspect(conn)
    has_continuation = conn.execute(
        text("SELECT EXISTS(SELECT 1 FROM vision_schema_version WHERE version=15)")
    ).scalar_one()
    expected = {
        "vision_revisions": {
            "id": "UUID",
            "run_id": "UUID",
            "record_id": "UUID",
            "owner_id": "UUID",
            "number": "INTEGER",
            "parent_id": "UUID",
            "source_digest": "TEXT",
            "content_digest": "TEXT",
            "normalization_version": "TEXT",
            "content": "JSONB",
            "source_snapshot": "JSONB",
            "saved_at": "TIMESTAMP",
        },
        "vision_revision_checks": {
            "id": "UUID",
            "run_id": "UUID",
            "revision_id": "UUID",
            "attempt": "INTEGER",
            "content_digest": "TEXT",
            "source_digest": "TEXT",
            "rule_version": "TEXT",
            "status": "TEXT",
            "created_at": "TIMESTAMP",
        },
        "vision_revision_operations": {
            "run_id": "UUID",
            "owner_id": "UUID",
            "operation_id": "UUID",
            "fingerprint": "TEXT",
            "http_status": "INTEGER",
            "receipt": "JSONB",
            "created_at": "TIMESTAMP",
        },
    }
    if has_continuation:
        expected["vision_revisions"]["continuation_source_id"] = "UUID"
    for table, columns in expected.items():
        actual = {x["name"]: x for x in inspector.get_columns(table)}
        if set(actual) != set(columns):
            raise RuntimeError(f"005 schema mismatch: {table} columns")
        for name, kind in columns.items():
            col = actual[name]
            if col["type"].__class__.__name__.upper() != kind or col["nullable"] != (
                table == "vision_revisions" and name in {"parent_id", "continuation_source_id"}
            ):
                raise RuntimeError(f"005 schema mismatch: {table}.{name}")
            if kind == "TIMESTAMP" and not col["type"].timezone:
                raise RuntimeError(f"005 schema mismatch: {table}.{name} timezone")
            if kind == "TIMESTAMP" and col["default"] != "now()":
                raise RuntimeError(f"005 schema mismatch: {table}.{name} default")
    draft = {x["name"]: x for x in inspector.get_columns("vision_review_drafts")}.get(
        "base_revision_id"
    )
    if (
        not draft
        or draft["type"].__class__.__name__.upper() != "UUID"
        or not draft["nullable"]
    ):
        raise RuntimeError("005 schema mismatch: draft base")
    definitions = {
        (row[0], row[1]): row[2]
        for row in conn.execute(
            text(
                "SELECT c.relname,k.conname,pg_get_constraintdef(k.oid) FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=current_schema() AND c.relname IN ('vision_revisions','vision_revision_checks','vision_revision_operations','vision_review_drafts')"
            )
        )
    }
    required = {
        "vision_revisions_pkey": "PRIMARY KEY (id)",
        "vision_revisions_run_number_key": "UNIQUE (run_id, number)",
        "vision_revisions_run_id_key": "UNIQUE (run_id, id)",
        "vision_revisions_number_positive": "CHECK ((number > 0))",
        "vision_revisions_run_id_fkey": "FOREIGN KEY (run_id) REFERENCES vision_research_runs(id)",
        "vision_revisions_record_id_fkey": "FOREIGN KEY (record_id) REFERENCES vision_image_records(id)",
        "vision_revisions_owner_id_fkey": "FOREIGN KEY (owner_id) REFERENCES vision_users(id)",
        "vision_revisions_parent_fkey": "FOREIGN KEY (run_id, parent_id) REFERENCES vision_revisions(run_id, id)",
        "vision_revision_checks_pkey": "PRIMARY KEY (id)",
        "vision_revision_checks_attempt_positive": "CHECK ((attempt > 0))",
        "vision_revision_checks_revision_fkey": "FOREIGN KEY (run_id, revision_id) REFERENCES vision_revisions(run_id, id)",
        "vision_revision_checks_revision_attempt_key": "UNIQUE (revision_id, attempt)",
        "vision_revision_operations_pkey": "PRIMARY KEY (run_id, operation_id)",
        "vision_revision_operations_run_id_fkey": "FOREIGN KEY (run_id) REFERENCES vision_research_runs(id)",
        "vision_revision_operations_owner_id_fkey": "FOREIGN KEY (owner_id) REFERENCES vision_users(id)",
        "vision_review_drafts_base_revision_id_fkey": "FOREIGN KEY (base_revision_id) REFERENCES vision_revisions(id)",
    }

    def relation(name):
        if name.startswith("vision_revision_checks_"):
            return "vision_revision_checks"
        if name.startswith("vision_revision_operations_"):
            return "vision_revision_operations"
        if name.startswith("vision_review_drafts_"):
            return "vision_review_drafts"
        return "vision_revisions"

    if any(
        definitions.get((relation(name), name)) != value
        for name, value in required.items()
    ):
        raise RuntimeError("005 schema mismatch: constraint")
    if has_continuation:
        continuation_draft = next((col for col in inspector.get_columns("vision_review_drafts")
                                   if col["name"]=="continuation_source_id"), None)
        if not continuation_draft or continuation_draft["type"].__class__.__name__.upper()!="UUID" or not continuation_draft["nullable"]:
            raise RuntimeError("015 schema mismatch: draft continuation")
        expected_fk="FOREIGN KEY (run_id, continuation_source_id) REFERENCES vision_revisions(run_id, id)"
        for key in (("vision_review_drafts","vision_draft_continuation_same_run"),
                    ("vision_revisions","vision_revision_continuation_same_run")):
            if definitions.get(key)!=expected_fk:
                raise RuntimeError("015 schema mismatch: continuation constraint")
    status = definitions.get(
        ("vision_revision_checks", "vision_revision_checks_status_check"), ""
    )
    if (
        status
        != "CHECK ((status = ANY (ARRAY['queued'::text, 'running'::text, 'completed'::text, 'failed'::text, 'interrupted'::text])))"
    ):
        raise RuntimeError("005 schema mismatch: check status")
    idx = conn.execute(
        text(
            "SELECT indexdef FROM pg_indexes WHERE schemaname=current_schema() AND indexname='vision_revisions_owner_run_number_idx'"
        )
    ).scalar_one_or_none()
    if (
        idx
        != "CREATE INDEX vision_revisions_owner_run_number_idx ON public.vision_revisions USING btree (owner_id, run_id, number DESC)"
    ):
        raise RuntimeError("005 schema mismatch: index")
    rules = {
        row[0]: " ".join(row[1].split())
        for row in conn.execute(
            text(
                "SELECT rulename,definition FROM pg_rules WHERE schemaname=current_schema() AND tablename='vision_revisions'"
            )
        )
    }
    expected_rules = {
        "vision_revision_no_update": "UPDATE",
        "vision_revision_no_delete": "DELETE",
    }
    if set(rules) != set(expected_rules) or any(
        not re.fullmatch(
            rf"CREATE RULE {name} AS ON {action} TO (?:public\.)?vision_revisions DO INSTEAD NOTHING;?",
            rules[name],
        )
        for name, action in expected_rules.items()
    ):
        raise RuntimeError("005 schema mismatch: immutable rules")


def validate_execution_schema(conn):
    inspector = inspect(conn)
    expected = {
        "vision_check_runtime": {
            "attempt_id": ("UUID", False),
            "execution_token": ("UUID", False),
            "lease_until": ("TIMESTAMP", False),
            "hard_deadline": ("TIMESTAMP", False),
            "started_at": ("TIMESTAMP", False),
            "finished_at": ("TIMESTAMP", True),
            "result": ("JSONB", True),
            "error_code": ("TEXT", True),
        },
        "vision_check_heads": {
            "revision_id": ("UUID", False),
            "attempt_id": ("UUID", False),
        },
        "vision_check_operations": {
            "run_id": ("UUID", False),
            "owner_id": ("UUID", False),
            "operation_id": ("UUID", False),
            "revision_id": ("UUID", False),
            "expected_attempt_id": ("UUID", False),
            "attempt_id": ("UUID", False),
            "created_at": ("TIMESTAMP", False),
        },
    }
    for table, columns in expected.items():
        actual = {c["name"]: c for c in inspector.get_columns(table)}
        if set(actual) != set(columns):
            raise RuntimeError(f"006 schema mismatch: {table} columns")
        for name, (kind, nullable) in columns.items():
            col = actual[name]
            if (
                col["type"].__class__.__name__.upper() != kind
                or col["nullable"] != nullable
                or (kind == "TIMESTAMP" and not col["type"].timezone)
            ):
                raise RuntimeError(f"006 schema mismatch: {table}.{name}")
            if (
                table == "vision_check_operations"
                and name == "created_at"
                and col["default"] != "now()"
            ):
                raise RuntimeError("006 schema mismatch: operation timestamp default")
    constraints = {
        (row[0], row[1]): row[2]
        for row in conn.execute(
            text(
                "SELECT c.relname,k.conname,pg_get_constraintdef(k.oid) FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=current_schema() AND c.relname IN ('vision_check_runtime','vision_check_heads','vision_check_operations')"
            )
        )
    }
    required = {
        ("vision_check_heads", "vision_check_heads_pkey"): "PRIMARY KEY (revision_id)",
        (
            "vision_check_heads",
            "vision_check_heads_revision_id_fkey",
        ): "FOREIGN KEY (revision_id) REFERENCES vision_revisions(id)",
        (
            "vision_check_heads",
            "vision_check_heads_attempt_id_key",
        ): "UNIQUE (attempt_id)",
        (
            "vision_check_heads",
            "vision_check_heads_attempt_fkey",
        ): "FOREIGN KEY (revision_id, attempt_id) REFERENCES vision_revision_checks(revision_id, id)",
        (
            "vision_check_runtime",
            "vision_check_runtime_pkey",
        ): "PRIMARY KEY (attempt_id)",
        (
            "vision_check_runtime",
            "vision_check_runtime_attempt_id_fkey",
        ): "FOREIGN KEY (attempt_id) REFERENCES vision_revision_checks(id)",
        (
            "vision_check_operations",
            "vision_check_operations_pkey",
        ): "PRIMARY KEY (run_id, operation_id)",
        (
            "vision_check_operations",
            "vision_check_operations_run_id_fkey",
        ): "FOREIGN KEY (run_id) REFERENCES vision_research_runs(id)",
        (
            "vision_check_operations",
            "vision_check_operations_owner_id_fkey",
        ): "FOREIGN KEY (owner_id) REFERENCES vision_users(id)",
        (
            "vision_check_operations",
            "vision_check_operations_revision_fkey",
        ): "FOREIGN KEY (run_id, revision_id) REFERENCES vision_revisions(run_id, id)",
        (
            "vision_check_operations",
            "vision_check_operations_expected_attempt_id_fkey",
        ): "FOREIGN KEY (expected_attempt_id) REFERENCES vision_revision_checks(id)",
        (
            "vision_check_operations",
            "vision_check_operations_attempt_id_fkey",
        ): "FOREIGN KEY (attempt_id) REFERENCES vision_revision_checks(id)",
    }
    if any(constraints.get(k) != v for k, v in required.items()):
        raise RuntimeError("006 schema mismatch: constraint")
    index = conn.execute(
        text(
            "SELECT indexdef FROM pg_indexes WHERE schemaname=current_schema() AND indexname='vision_revision_checks_queue_idx'"
        )
    ).scalar_one_or_none()
    if (
        index
        != "CREATE INDEX vision_revision_checks_queue_idx ON public.vision_revision_checks USING btree (status, created_at, id)"
    ):
        raise RuntimeError("006 schema mismatch: index")
    unique_index = conn.execute(
        text(
            "SELECT indexdef FROM pg_indexes WHERE schemaname=current_schema() AND indexname='vision_revision_checks_revision_id_id_idx'"
        )
    ).scalar_one_or_none()
    if (
        unique_index
        != "CREATE UNIQUE INDEX vision_revision_checks_revision_id_id_idx ON public.vision_revision_checks USING btree (revision_id, id)"
    ):
        raise RuntimeError("006 schema mismatch: check identity index")
