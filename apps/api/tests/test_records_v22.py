"""Local account and sample guide acceptance on disposable PostgreSQL."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_records_v17 import ORIGIN, context, login, report  # noqa: F401

from medical_vision_api.identity import COOKIE, digest
from medical_vision_api.manage import apply_migrations

ROOT = Path(__file__).resolve().parents[3]
GUIDE = "/api/samples/sample-1/guide"


def test_guide_uses_approved_sample_and_only_current_owner(context, monkeypatch):  # noqa: F811
    first, accounts, app, _ = context
    manifest = ROOT / "data/samples/approved/manifest.json"
    if not manifest.is_file():
        pytest.skip("registered local sample files required")
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(manifest))
    assert first.get(GUIDE).json()["record"] is None
    assert first.get(GUIDE).json()["available"] is True
    staged = first.post("/api/image-inputs", data={"sample_id": "sample-1"})
    assert staged.status_code == 200, staged.text
    confirmed = first.post(
        f"/api/image-inputs/{staged.json()['id']}/confirm", json={"confirmed": True}
    )
    assert confirmed.status_code == 200, confirmed.text
    record = confirmed.json()["id"]
    assert first.get(GUIDE).json()["record"] == {
        "id": record, "run_id": None, "status": None, "revision_id": None,
    }
    with TestClient(app, headers=ORIGIN) as other:
        login(other, accounts["b"])
        assert other.get(GUIDE).json()["record"] is None
        assert other.get("/api/samples/other/guide").status_code == 404


def test_legacy_accounts_migrate_and_remain_manageable(context):  # noqa: F811
    first, accounts, app, engine = context
    settings = first.get("/api/auth/settings").json()
    owner = uuid.UUID(settings["id"])
    assert settings == {**first.get("/api/auth/me").json(), "status": "active"}
    assert settings["role"] == "user"
    root = f"/api/research-runs/{accounts['a']['runs'][0]}"
    revision = accounts["a"]["revisions"][0]
    before_report = report(first, root, revision)
    attempt = before_report["selection"]["attemptId"]
    export_access = f"{root}/revisions/{revision}/report/attempts/{attempt}/access"
    migrations = ROOT / "apps/api/migrations"
    pending_id, legacy_code = uuid.uuid4(), uuid.uuid4().hex
    pending_login = {"username": "pending_" + pending_id.hex, "password": uuid.uuid4().hex}
    with engine.begin() as conn:
        assert conn.execute(text("SELECT max(version) FROM vision_schema_version")).scalar_one() == 26
        before_account = conn.execute(
            text("SELECT id,role,password_hash FROM vision_users WHERE id=:id"), {"id": owner}
        ).one()
        conn.execute(
            text("DELETE FROM vision_sessions WHERE user_id=:id AND token_hash<>:current"),
            {"id": owner, "current": digest(first.cookies[COOKIE])},
        )
        conn.execute(
            text("INSERT INTO vision_users(id,username,role) VALUES (:id,:username,'user')"),
            {"id": pending_id, "username": pending_login["username"]},
        )
        conn.execute(
            text("INSERT INTO vision_invites VALUES (:id,:code,now()+interval '1 hour')"),
            {"id": pending_id, "code": digest(legacy_code)},
        )
    disabled_at = None
    for _ in range(2):
        with engine.begin() as conn:
            apply_migrations(conn, migrations)
            assert conn.execute(text("SELECT max(version) FROM vision_schema_version")).scalar_one() == 27
            assert conn.execute(text("SELECT to_regclass('vision_invites')")).scalar_one() is None
            row = conn.execute(
                text("SELECT disabled_at,password_hash FROM vision_users WHERE id=:id"),
                {"id": pending_id},
            ).one()
            assert row.disabled_at and row.password_hash is None
            assert disabled_at is None or row.disabled_at == disabled_at
            disabled_at = row.disabled_at
    assert report(first, root, revision) == before_report

    with (
        TestClient(app, headers=ORIGIN) as second,
        TestClient(app, headers=ORIGIN) as admin,
        TestClient(app, headers=ORIGIN) as other,
        TestClient(app, headers=ORIGIN) as anonymous,
    ):
        login(second, accounts["a"])
        login(admin, accounts["admin"])
        login(other, accounts["b"])
        admin_settings = admin.get("/api/auth/settings").json()
        assert admin_settings == {**admin.get("/api/auth/me").json(), "status": "active"}
        assert admin_settings["role"] == "admin"
        path = f"/api/users/{owner}/disable"
        assert anonymous.get("/api/auth/settings").status_code == 401
        assert anonymous.post(path).status_code == 401
        assert other.post(path).status_code == 403
        assert admin.post(path, headers={"Origin": "http://localhost:15173"}).status_code == 403
        assert admin.post(f"/api/users/{admin_settings['id']}/disable").status_code == 409
        assert first.get(export_access).status_code == second.get(export_access).status_code == 200
        assert other.get(export_access).status_code == 404

        with engine.begin() as conn:
            conn.exec_driver_sql("""
                CREATE FUNCTION v22_fail_revocation() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN RAISE EXCEPTION 'simulated session delete failure'; END;
                $$
            """)
            conn.exec_driver_sql("""
                CREATE TRIGGER v22_fail_revocation BEFORE DELETE ON vision_sessions
                FOR EACH ROW EXECUTE FUNCTION v22_fail_revocation()
            """)
        try:
            assert admin.post(path).status_code == 503
        finally:
            with engine.begin() as conn:
                conn.exec_driver_sql("DROP TRIGGER v22_fail_revocation ON vision_sessions")
                conn.exec_driver_sql("DROP FUNCTION v22_fail_revocation()")
        assert first.get(export_access).status_code == second.get(export_access).status_code == 200
        assert report(first, root, revision) == before_report
        with engine.connect() as conn:
            assert conn.execute(
                text("SELECT disabled_at FROM vision_users WHERE id=:id"), {"id": owner}
            ).scalar_one() is None

        assert admin.post(path).json() == {
            "id": str(owner), "state": "disabled", "changed": True, "revoked_sessions": 2,
        }
        for browser in (first, second):
            assert browser.get("/api/auth/settings").status_code == 401
            assert browser.get(export_access).status_code == 401
            assert browser.get(GUIDE).status_code == 401
        credentials = {key: accounts["a"][key] for key in ("username", "password")}
        assert anonymous.post("/api/auth/login", json=credentials).status_code == 401
        assert other.get(f"/api/research-runs/{accounts['b']['runs'][0]}").status_code == 200
        assert other.get(export_access).status_code == 404
        assert admin.post(path).json() == {
            "id": str(owner), "state": "disabled", "changed": False, "revoked_sessions": 0,
        }
        listed = next(item for item in admin.get("/api/users").json() if item["id"] == str(owner))
        assert (listed["state"], listed["active"], listed["role"]) == ("disabled", False, "user")
        with engine.connect() as conn:
            assert conn.execute(
                text("SELECT id,role,password_hash FROM vision_users WHERE id=:id"), {"id": owner}
            ).one() == before_account
            assert conn.execute(text("""
                SELECT r.owner_id, r.content_digest, r.source_digest, c.id
                FROM vision_revisions r JOIN vision_revision_checks c ON c.revision_id=r.id
                WHERE r.id=:revision AND c.id=:attempt
            """), {"revision": uuid.UUID(revision), "attempt": uuid.UUID(attempt)}).one() == (
                owner, before_report["selection"]["contentDigest"],
                before_report["selection"]["sourceDigest"], uuid.UUID(attempt),
            )

        assert admin.post(f"/api/users/{owner}/enable").json()["state"] == "active"
        assert first.get(export_access).status_code == 401
        login(first, accounts["a"])
        assert report(first, root, revision) == before_report
        assert other.get(export_access).status_code == 404

        _assert_direct_account_management(app, admin, other, anonymous, pending_id, pending_login, legacy_code)


def _assert_direct_account_management(app, admin, other, anonymous, pending_id, pending_login, legacy_code):
    pending = next(item for item in admin.get("/api/users").json() if item["id"] == str(pending_id))
    assert (pending["username"], pending["state"], pending["has_password"]) == (
        pending_login["username"], "pending", False,
    )
    assert admin.post("/api/users/invite", json={"username": pending["username"], "role": "user"}).status_code == 404
    assert anonymous.post("/api/auth/setup", json={"code": legacy_code, "password": pending_login["password"]}).status_code == 404
    prefix = f"/api/users/{pending_id}"
    assert admin.post(prefix + "/enable").status_code == 409
    assert admin.post(prefix + "/reset-password", json={"password": pending_login["password"]}).json()["state"] == "disabled"
    assert anonymous.post("/api/auth/login", json=pending_login).status_code == 401
    assert admin.post(prefix + "/enable").json()["state"] == "active"
    assert anonymous.post("/api/auth/login", json=pending_login).json()["id"] == str(pending_id)

    user = {"username": "direct_" + uuid.uuid4().hex, "password": uuid.uuid4().hex}
    attempted = {"role": "user", **user}
    assert other.get("/api/users").status_code == 403
    assert other.post("/api/users", json=attempted).status_code == 403
    for action in ("/enable", "/disable", "/reset-password"):
        assert other.post(prefix + action, json={"password": user["password"]}).status_code == 403
    assert admin.post("/api/users", json={**attempted, "role": "owner"}).status_code == 422
    wrong_origin = {"Origin": "http://localhost:15173"}
    assert admin.post("/api/users", json=attempted, headers=wrong_origin).status_code == 403
    denied = admin.post("/api/users", json={**attempted, "password": "short"})
    assert denied.status_code == 422 and "input" not in denied.text and "short" not in denied.text
    response = admin.post("/api/users", json=attempted)
    assert response.status_code == 201, response.text
    assert user["password"] not in response.text
    created = response.json()
    assert created["role"] == "user" and created["state"] == "active" and created["has_password"]
    assert admin.post("/api/users", json={**attempted, "role": "admin"}).status_code == 409

    with TestClient(app, headers=ORIGIN) as second:
        assert anonymous.post("/api/auth/login", json=user).json()["id"] == created["id"]
        login(second, user)
        fresh = {"username": user["username"], "password": uuid.uuid4().hex}
        reset = f"/api/users/{created['id']}/reset-password"
        assert admin.post(reset, json={"password": fresh["password"]}).json()["revoked_sessions"] == 2
        assert anonymous.get("/api/auth/me").status_code == second.get("/api/auth/me").status_code == 401
        assert second.post("/api/auth/login", json=user).status_code == 401
        assert anonymous.post("/api/auth/login", json=fresh).json()["id"] == created["id"]

        additional_admin = {"username": "another_" + uuid.uuid4().hex, "password": uuid.uuid4().hex}
        created_admin = admin.post("/api/users", json={**additional_admin, "role": "admin"})
        assert created_admin.status_code == 201
        existing_admin = admin.get("/api/auth/me").json()
        assert second.post("/api/auth/login", json=additional_admin).json()["role"] == "admin"
        gate = Barrier(2)

        def mutual_disable(browser, target):
            gate.wait(timeout=5)
            return browser.post(f"/api/users/{target}/disable").status_code

        with ThreadPoolExecutor(2) as pool:
            requests = (
                pool.submit(mutual_disable, admin, created_admin.json()["id"]),
                pool.submit(mutual_disable, second, existing_admin["id"]),
            )
            assert sorted(result.result(timeout=12) for result in requests) == [200, 401]
        survivor = admin if admin.get("/api/auth/me").status_code == 200 else second
        remaining = [item for item in survivor.get("/api/users").json() if item["role"] == "admin" and item["active"]]
        assert len(remaining) == 1
        assert survivor.post(f"/api/users/{remaining[0]['id']}/disable").status_code == 409
