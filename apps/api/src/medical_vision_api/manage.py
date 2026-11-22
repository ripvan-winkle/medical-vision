"""Operator-only schema, account provisioning and input maintenance."""

import os
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .db import build_engine

MIGRATIONS = Path(__file__).resolve().parent.parent.parent / "migrations"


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


def prepare_accounts(passwords, *, require_current=False) -> None:
    from .account_provisioning import AccountProvisioningError, ensure_initial_accounts
    from .identity import lock_account_management

    engine = build_engine(Settings.from_env())
    try:
        with engine.begin() as conn:
            lock_account_management(conn)
            if require_current:
                latest = max(int(path.name[:3]) for path in MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
                has_schema = conn.execute(text(
                    "SELECT to_regclass('public.vision_schema_version') IS NOT NULL"
                )).scalar_one()
                if not has_schema or conn.execute(text(
                    "SELECT max(version) FROM vision_schema_version"
                )).scalar_one() != latest:
                    raise AccountProvisioningError("运行中的 API 需要迁移。请先停止写入、完成备份，再停止服务并执行 up")
            else:
                apply_migrations(conn, MIGRATIONS)
            ensure_initial_accounts(conn, passwords)
    except SQLAlchemyError:
        raise AccountProvisioningError("账号初始化未提交，请检查数据库与迁移版本后重新执行部署") from None
    finally:
        engine.dispose()


def main() -> None:
    from .account_provisioning import (
        AccountProvisioningError,
        read_initial_passwords,
        verify_initial_logins,
    )

    if len(sys.argv) != 2 or sys.argv[1] not in (
        "migrate", "prepare-accounts", "verify-accounts", "cleanup-inputs"
    ):
        raise SystemExit("Use migrate, prepare-accounts, verify-accounts or cleanup-inputs")
    action = sys.argv[1]
    if action in ("prepare-accounts", "verify-accounts"):
        local = os.environ.get("VISION_LOCAL_HTTP")
        origin = os.environ.get("VISION_TRUSTED_ORIGIN")
        production = (local, origin) == ("0", "https://vision.winklelabs.com")
        if production:
            if not os.environ.get("VISION_DATABASE_PASSWORD_FILE") or os.environ.get("VISION_DATABASE_URL"):
                raise SystemExit("Production secret-file configuration required")
        elif (local, origin) != ("1", "http://127.0.0.1:15173"):
            raise SystemExit("Explicit development or production configuration required")
        try:
            passwords = read_initial_passwords()
            if action == "prepare-accounts":
                prepare_accounts(passwords)
                print("数据库迁移与两个初始账号核对完成")
            else:
                verify_initial_logins(passwords, production=production)
        except (AccountProvisioningError, ValueError) as error:
            raise SystemExit(str(error)) from None
        return
    engine = build_engine(Settings.from_env())
    try:
        if action == "migrate":
            from .identity import lock_account_management

            with engine.begin() as conn:
                lock_account_management(conn)
                apply_migrations(conn, MIGRATIONS)
            print("Migrations applied")
        else:
            from .image_routes import cleanup_expired

            print(f"Expired inputs removed: {cleanup_expired(engine)}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
