"""Opt-in isolated PG tests for C input and owner-protected thumbnails."""

from io import BytesIO

from PIL import Image
from sqlalchemy import text
from test_v04_recovery_integration import stage

pytest_plugins = ("test_v04_recovery_integration",)


def test_owned_thumbnail_confirm_idempotency_and_no_run(context):
    ctx = context
    input_id, record_id = stage(ctx)
    again = ctx["a"].post(f"/api/image-inputs/{input_id}/confirm", json={"confirmed": True})
    assert again.status_code == 200 and again.json()["id"] == record_id
    response = ctx["a"].get(f"/api/image-records/{record_id}/thumbnail")
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    with Image.open(BytesIO(response.content)) as image:
        assert image.format == "PNG" and max(image.size) <= 160
    for client in (ctx["b"], ctx["admin"]):
        assert client.get(f"/api/image-records/{record_id}").status_code == 404
        assert client.get(f"/api/image-records/{record_id}/image").status_code == 404
        assert client.get(f"/api/image-records/{record_id}/thumbnail").status_code == 404
    with ctx["engine"].connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM vision_research_runs WHERE record_id=:id"), {"id": record_id}).scalar_one() == 0
