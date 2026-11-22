"""Regression coverage for atomic, repeatable initialization and existing accounts."""

import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api import identity, manage
from medical_vision_api.account_provisioning import (
    INITIAL_ROLES,
    AccountProvisioningError,
    read_initial_passwords,
)
from medical_vision_api.config import Settings

PASSWORDS = {"superadmin": "synthetic-admin-password", "adminuser": "synthetic-user-password"}
ORIGIN = {"Origin": "http://127.0.0.1:15173"}


def credentials_file(tmp_path, monkeypatch, data):
    path = tmp_path / "accounts.json"
    path.touch(mode=0o600)
    path.write_text(json.dumps(data))
    monkeypatch.setenv("VISION_INITIAL_ACCOUNTS_FILE", str(path))
    return path


@pytest.mark.parametrize("length", [5, 6, 256, 257])
def test_password_matches_create_and_login_limits(tmp_path, monkeypatch, length):
    credentials_file(tmp_path, monkeypatch, {**PASSWORDS, "superadmin": "x" * length})
    if 6 <= length <= 256:
        assert len(read_initial_passwords()["superadmin"]) == length
    else:
        with pytest.raises(AccountProvisioningError, match="superadmin"):
            read_initial_passwords()


def test_missing_or_exposed_private_file_does_not_reach_database(tmp_path, monkeypatch):
    def unexpected_database(_):
        pytest.fail("Invalid credentials must stop deployment before connecting")

    monkeypatch.setattr(manage, "build_engine", unexpected_database)
    monkeypatch.setattr("sys.argv", ["manage", "prepare-accounts"])
    monkeypatch.setenv("VISION_LOCAL_HTTP", "1")
    monkeypatch.setenv("VISION_TRUSTED_ORIGIN", ORIGIN["Origin"])
    path = credentials_file(tmp_path, monkeypatch, {"superadmin": PASSWORDS["superadmin"]})
    with pytest.raises(SystemExit, match="adminuser"):
        manage.main()
    path.write_text(json.dumps(PASSWORDS))
    path.chmod(0o644)
    with pytest.raises(SystemExit, match="0600"):
        manage.main()
    path.unlink()
    with pytest.raises(SystemExit, match="无法读取"):
        manage.main()


@pytest.fixture
def isolated_accounts_db(monkeypatch):
    url_text = os.environ.get("VISION_V51_TEST_URL")
    if not url_text:
        pytest.skip("requires disposable Vision v0.51 PostgreSQL")
    url = make_url(url_text)
    assert (url.host, url.database, url.drivername) == ("127.0.0.1", "vision_v51_test", "postgresql+psycopg")
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    name = f"vision_v51_{uuid.uuid4().hex}"
    with admin.connect() as conn:
        assert conn.execute(text("SELECT value FROM v51_test_marker")).scalar_one() == os.environ["VISION_V51_TEST_MARKER"]
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    temp_url = url.set(database=name).render_as_string(hide_password=False)
    engine = create_engine(temp_url)
    monkeypatch.setattr(Settings, "from_env", lambda: Settings(temp_url))
    monkeypatch.setenv("VISION_LOCAL_HTTP", "1")
    monkeypatch.setenv("VISION_TRUSTED_ORIGIN", ORIGIN["Origin"])
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}"'))
        admin.dispose()


def fetch_accounts(engine):
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT username, id, role, password_hash, disabled_at FROM vision_users ORDER BY username
        """)).mappings()
        return {row["username"]: dict(row) for row in rows}


@pytest.mark.parametrize("has_legacy_admin", [False, True])
def test_first_start_concurrent_restart_and_verified_logins(isolated_accounts_db, has_legacy_admin, tmp_path):
    engine = isolated_accounts_db
    legacy_id = uuid.uuid4()
    if has_legacy_admin:
        for migration in manage.MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"):
            if int(migration.name[:3]) <= 26:
                (tmp_path / migration.name).symlink_to(migration)
        with engine.begin() as conn:
            manage.apply_migrations(conn, tmp_path)
            conn.execute(text("""
                INSERT INTO vision_users (id, username, role, password_hash)
                VALUES (:id, 'legacy-admin', 'admin', :password)
            """), {"id": legacy_id, "password": identity.hash_password("legacy-fixture-private")})

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = (pool.submit(manage.prepare_accounts, PASSWORDS) for _ in range(2))
        first.result()
        second.result()
    created = fetch_accounts(engine)
    assert set(created) == {*INITIAL_ROLES, *({"legacy-admin"} if has_legacy_admin else set())}
    if has_legacy_admin:
        assert created["legacy-admin"]["id"] == legacy_id
    manage.prepare_accounts(PASSWORDS, require_current=True)
    assert fetch_accounts(engine) == created

    app = FastAPI()
    app.state.engine = engine
    app.include_router(identity.router)
    with TestClient(app, headers=ORIGIN) as admin, TestClient(app, headers=ORIGIN) as user:
        for client, (name, role) in zip((admin, user), INITIAL_ROLES.items(), strict=True):
            assert client.post("/api/auth/login", json={"username": name, "password": PASSWORDS[name]}).status_code == 200
            me = client.get("/api/auth/me")
            assert me.status_code == 200
            assert (me.json()["username"], me.json()["role"], me.json()["id"]) == (name, role, str(created[name]["id"]))
        assert admin.get("/api/users").status_code == 200
        assert user.get("/api/users").status_code == 403
        assert admin.cookies[identity.COOKIE] != user.cookies[identity.COOKIE]


@pytest.mark.parametrize("conflict", ["role", "password", "disabled"])
def test_conflict_is_explicit_and_other_account_is_not_committed(isolated_accounts_db, conflict):
    engine = isolated_accounts_db
    with engine.begin() as conn:
        manage.apply_migrations(conn, manage.MIGRATIONS)
        conn.execute(text("""
            INSERT INTO vision_users (id, username, role, password_hash, disabled_at)
            VALUES (:id, 'adminuser', :role, :password, CASE WHEN :disabled THEN now() ELSE NULL END)
        """), {"id": uuid.uuid4(), "role": "admin" if conflict == "role" else "user",
               "password": identity.hash_password("wrong" if conflict == "password" else PASSWORDS["adminuser"]),
               "disabled": conflict == "disabled"})
    before = fetch_accounts(engine)
    with pytest.raises(AccountProvisioningError, match="adminuser"):
        manage.prepare_accounts(PASSWORDS)
    assert fetch_accounts(engine) == before
