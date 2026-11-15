"""Explicit operator-only migrations and initial admin bootstrap."""

import getpass
import os
import re
import sys
import uuid
from pathlib import Path

from sqlalchemy import text

from .config import Settings
from .db import build_engine
from .identity import hash_password


def apply_migrations(conn, migrations):
    for file in sorted(migrations.glob("[0-9][0-9][0-9]_*.sql")):
        if (
            file.name == "005_review_revisions.sql"
            and conn.execute(
                text("SELECT to_regclass('public.vision_revisions') IS NOT NULL")
            ).scalar_one()
        ):
            from .revision_schema import validate_revision_schema

            validate_revision_schema(conn)
        if (
            file.name == "006_revision_check_execution.sql"
            and conn.execute(
                text("SELECT to_regclass('public.vision_check_runtime') IS NOT NULL")
            ).scalar_one()
        ):
            from .revision_schema import validate_execution_schema

            validate_execution_schema(conn)
        for statement in file.read_text().split(";"):
            if statement.strip():
                conn.execute(text(statement))
        if file.name == "005_review_revisions.sql":
            from .revision_schema import validate_revision_schema

            validate_revision_schema(conn)
        if file.name == "006_revision_check_execution.sql":
            from .revision_schema import validate_execution_schema

            validate_execution_schema(conn)


def main() -> None:
    if sys.argv[1:] not in (["migrate"], ["bootstrap-admin"], ["cleanup-inputs"]):
        raise SystemExit("Use migrate or bootstrap-admin")
    engine = build_engine(Settings.from_env())
    try:
        if sys.argv[1] == "migrate":
            migrations = Path(__file__).resolve().parent.parent.parent / "migrations"
            with engine.begin() as conn:
                apply_migrations(conn, migrations)
            print("Migrations applied")
        elif sys.argv[1] == "cleanup-inputs":
            from .image_routes import cleanup_expired

            print(f"Expired inputs removed: {cleanup_expired(engine)}")
        else:
            if (
                os.environ.get("VISION_LOCAL_HTTP") != "1"
                or os.environ.get("VISION_TRUSTED_ORIGIN") != "http://127.0.0.1:15173"
            ):
                raise SystemExit("Bootstrap requires explicit local development mode")
            name = input("Administrator username: ").strip()
            first = getpass.getpass("Password: ")
            second = getpass.getpass("Confirm password: ")
            if (
                not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", name)
                or not 6 <= len(first) <= 256
                or first != second
            ):
                raise SystemExit("Invalid input")
            with engine.begin() as conn:
                conn.execute(text("SELECT pg_advisory_xact_lock(4905101)"))
                if conn.execute(
                    text("SELECT EXISTS(SELECT 1 FROM vision_users WHERE role='admin')")
                ).scalar_one():
                    raise SystemExit("Admin already exists")
                conn.execute(
                    text(
                        "INSERT INTO vision_users(id,username,role,password_hash) VALUES (:id,:name,'admin',:password)"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "name": name,
                        "password": hash_password(first),
                    },
                )
            print("Administrator initialized")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
