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


def test_research_upload_depth_gate_and_existing_unrun_inputs(context, monkeypatch):
    import hashlib
    import uuid

    from medical_vision_api import research
    from medical_vision_api.images import UNSUPPORTED_BIT_DEPTH_MESSAGE, normalize_image

    ctx = context
    client = ctx["a"]
    owner = client.get("/api/auth/me").json()["id"]
    depth = BytesIO()
    Image.new("I;16", (4, 3), 2048).save(depth, format="PNG")
    original = depth.getvalue()
    normalized = normalize_image(original).content

    def upload(data, filename, content_type):
        return client.post("/api/image-inputs", files={"file": (filename, data, content_type)})

    def refused(response):
        assert response.status_code == 415 and response.json()["detail"] == UNSUPPORTED_BIT_DEPTH_MESSAGE

    refused(upload(original, "depth16.png", "image/png"))
    refused(upload(original, "renamed.jpeg", "image/jpeg"))
    assert not list(ctx["tmp"].iterdir())
    with ctx["engine"].begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM vision_image_inputs WHERE owner_id=:owner"),
                            {"owner": owner}).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM vision_image_records WHERE owner_id=:owner"),
                            {"owner": owner}).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM vision_research_runs WHERE owner_id=:owner"),
                            {"owner": owner}).scalar_one() == 0
        input_ids = [uuid.uuid4(), uuid.uuid4()]
        for input_id in input_ids:
            (ctx["tmp"] / f"{input_id.hex}.png").write_bytes(normalized)
            conn.execute(text("""
                INSERT INTO vision_image_inputs
                    (id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key)
                VALUES(:id,:owner,'upload','上传图片','未知',:input,:saved,4,3,:size,:key)
            """), {"id": input_id, "owner": owner, "input": hashlib.sha256(original).hexdigest(),
                   "saved": hashlib.sha256(normalized).hexdigest(), "size": len(normalized), "key": input_id.hex})
        record = uuid.uuid4()
        conn.execute(text("INSERT INTO vision_image_records(id,owner_id,input_id) VALUES(:id,:owner,:input)"),
                     {"id": record, "owner": owner, "input": input_ids[1]})
    refused(client.post(f"/api/image-inputs/{input_ids[0]}/confirm", json={"confirmed": True}))
    refused(client.post(f"/api/image-records/{record}/run"))
    assert client.get(f"/api/image-records/{record}/image").content == normalized
    with ctx["engine"].begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM vision_image_records WHERE owner_id=:owner"),
                            {"owner": owner}).scalar_one() == 1
        assert conn.execute(text("SELECT count(*) FROM vision_research_runs WHERE owner_id=:owner"),
                            {"owner": owner}).scalar_one() == 0
        # Simulate a run already queued by the old application, bypassing current route checks.
        old_run = uuid.uuid4()
        conn.execute(text("""
            INSERT INTO vision_research_runs(id,record_id,owner_id,status,run_number)
            VALUES(:id,:record,:owner,'queued',1)
        """), {"id": old_run, "record": record, "owner": owner})
        conn.execute(text("""
            INSERT INTO vision_research_stages(run_id,name,position,status)
            VALUES(:id,:name,:position,'queued')
        """), [{"id": old_run, "name": name, "position": index} for index, name in enumerate(research.STAGES)])

    def unexpected_cv(row):
        raise AssertionError("unexpected real CV call")

    monkeypatch.setattr(research, "run_cv", unexpected_cv)
    research.execute_run(ctx["engine"], old_run)
    rejected = client.get(f"/api/research-runs/{old_run}").json()
    assert rejected["status"] == "failed" and rejected["evidence"] is None
    assert rejected["stages"][0]["error_code"] == "unsupported_bit_depth"
    refused(client.post(f"/api/research-runs/{old_run}/retry", headers={"Idempotency-Key": str(uuid.uuid4())}))
    refused(client.post(f"/api/image-records/{record}/runs", json={"expected_run_id": str(old_run)},
                        headers={"Idempotency-Key": str(uuid.uuid4())}))
    assert client.get(f"/api/research-runs/{old_run}").json() == rejected

    jpeg = BytesIO()
    Image.new("L", (8, 6), 75).save(jpeg, format="JPEG")
    jpeg_data = jpeg.getvalue()
    monkeypatch.setenv("VISION_V03_TEST_IMAGE_HASHES", ",".join(
        hashlib.sha256(data).hexdigest() for data in (ctx["data"], jpeg_data)
    ))
    for data, name, format in ((ctx["data"], "8.png", "image/png"), (jpeg_data, "replacement.jpg", "image/jpeg")):
        staged = upload(data, name, format).raise_for_status().json()["id"]
        confirmed = client.post(f"/api/image-inputs/{staged}/confirm", json={"confirmed": True})
        new_record = confirmed.raise_for_status().json()["id"]
        new_run = client.post(f"/api/image-records/{new_record}/run").raise_for_status().json()["id"]
        result = client.get(f"/api/research-runs/{new_run}").json()
        assert result["status"] == "succeeded" and result["evidence"]["is_synthetic"]
        assert len(result["evidence"]["items"]) == 5
