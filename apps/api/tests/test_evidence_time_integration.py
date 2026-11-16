"""Opt-in isolated database verification for owner-scoped Evidence timestamps."""

import uuid
from datetime import datetime

from sqlalchemy import text
from test_v04_recovery_integration import stage

pytest_plugins = ("test_v04_recovery_integration",)


def test_evidence_timestamp_is_persisted_value_and_owner_scoped(context):
    ctx = context
    _, record = stage(ctx)
    run = ctx["a"].post(f"/api/image-records/{record}/run").json()["id"]
    response = ctx["a"].get(f"/api/research-runs/{run}")
    assert response.status_code == 200
    actual = datetime.fromisoformat(response.json()["evidence"]["created_at"])
    with ctx["engine"].connect() as conn:
        stored = conn.execute(
            text("SELECT created_at FROM vision_research_evidence WHERE run_id=:id"),
            {"id": uuid.UUID(run)},
        ).scalar_one()
    assert actual == stored
    for client in (ctx["b"], ctx["admin"]):
        assert client.get(f"/api/research-runs/{run}").status_code == 404
