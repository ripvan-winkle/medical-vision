"""Local account and sample guide acceptance on disposable PostgreSQL."""

import uuid
from pathlib import Path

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


def test_v22_migration_and_atomic_disable(context):  # noqa: F811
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
    with engine.begin() as conn:
        assert conn.execute(text("SELECT max(version) FROM vision_schema_version")).scalar_one() == 20
        before_account = conn.execute(
            text("SELECT id,role,password_hash FROM vision_users WHERE id=:id"), {"id": owner}
        ).one()
        conn.execute(
            text("DELETE FROM vision_sessions WHERE user_id=:id AND token_hash<>:current"),
            {"id": owner, "current": digest(first.cookies[COOKIE])},
        )
    for _ in range(2):
        with engine.begin() as conn:
            apply_migrations(conn, ROOT / "apps/api/migrations")
            assert conn.execute(text("SELECT max(version) FROM vision_schema_version")).scalar_one() == 21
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

        pending_name = "pending_" + uuid.uuid4().hex
        invite = admin.post("/api/users/invite", json={"username": pending_name, "role": "user"})
        assert invite.status_code == 200
        pending = next(item for item in admin.get("/api/users").json() if item["username"] == pending_name)
        assert admin.post(f"/api/users/{pending['id']}/disable").status_code == 200
        assert anonymous.post("/api/auth/setup", json={
            "code": invite.json()["code"], "password": uuid.uuid4().hex,
        }).status_code == 400
        assert admin.post("/api/users/invite", json={"username": pending_name, "role": "user"}).status_code == 409
