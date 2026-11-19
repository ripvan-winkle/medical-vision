"""Protected originals and region validation on disposable PostgreSQL."""

import hashlib
import uuid
from copy import deepcopy

from fastapi.testclient import TestClient
from sqlalchemy import text
from test_records_v17 import ORIGIN, context, create, login, report  # noqa: F401

from medical_vision_api import image_regions, research


def test_original_and_region_catalog_are_bound_and_read_only(context, monkeypatch, tmp_path):  # noqa: F811
    owner, accounts, app, engine = context
    run = accounts["a"]["runs"][0]
    path = f"/api/research-runs/{run}"
    later_path = f"/api/research-runs/{accounts['a']['second_run']}"
    run_before = owner.get(path).json()
    fixed_before = report(owner, path, accounts["a"]["revisions"][0])
    prepared = create(owner, later_path, accounts["a"]["second_revisions"][0])
    assert prepared.status_code == 200, prepared.text
    draft_before = owner.get(later_path + "/draft").json()
    assert draft_before["draft"]["content"]["note"]
    record = run_before["record_id"]

    def reject_model(*args, **kwargs):
        raise AssertionError("image viewer must never invoke a model")

    monkeypatch.setattr(research, "execute_run", reject_model)
    original = owner.get(path + "/original")
    assert original.status_code == 200
    assert "no-store" in original.headers["Cache-Control"].split(", ")
    assert original.headers["X-Vision-Run"] == run
    assert original.headers["X-Vision-Record"] == record
    assert original.content == owner.get(f"/api/image-records/{record}/image").content
    sha = hashlib.sha256(original.content).hexdigest()
    assert sha == original.headers["X-Vision-Image-SHA256"] == run_before["evidence"]["saved_sha256"]
    empty = {"run_id": run, "record_id": record, "catalog": None}
    assert owner.get(path + "/image-regions").json() == empty
    detail = owner.get(f"/api/image-records/{record}").json()
    catalog = {
        "input_sha256": run_before["evidence"]["input_sha256"],
        "saved_sha256": sha,
        "width": detail["width"],
        "height": detail["height"],
        "coordinates": "saved-image-pixels",
        "source": {
            "kind": "synthetic",
            "title": "v0.23 geometry fixture",
            "version": "1",
            "locator": "fixture row 1",
            "asset_sha256": hashlib.sha256(b"geometry fixture v1").hexdigest(),
        },
        "boxes": [
            {"reference": "E1", "x": 2, "y": 3, "width": 6, "height": 7},
            {"reference": "E1", "x": 14, "y": 3, "width": 6, "height": 5},
            {"reference": "E3", "x": 9, "y": 10, "width": 10, "height": 8},
        ],
    }
    monkeypatch.setattr(image_regions, "REVIEWED_REGIONS", {sha: catalog})
    assert owner.get(path + "/image-regions").json() == {**empty, "catalog": catalog}
    later = owner.get(later_path + "/image-regions").json()
    assert later["run_id"] != run and later["record_id"] == record and later["catalog"] == catalog
    assert owner.get(later_path + "/original").content == original.content

    for replace in (
        {"input_sha256": "a" * 64},
        {"saved_sha256": "b" * 64},
        {"width": detail["width"] + 1},
        {"source": {**catalog["source"], "asset_sha256": "unverified"}},
        {"source": {**catalog["source"], "kind": "model-score"}},
        {"source": {**catalog["source"], "kind": "reviewed"}},
        {"boxes": [{**catalog["boxes"][0], "x": detail["width"]}]},
        {"boxes": [{**catalog["boxes"][0], "height": 0}]},
        {"boxes": [{**catalog["boxes"][0], "reference": "E6"}]},
    ):
        monkeypatch.setitem(image_regions.REVIEWED_REGIONS, sha, {**deepcopy(catalog), **replace})
        assert owner.get(path + "/image-regions").json() == empty
    monkeypatch.setitem(image_regions.REVIEWED_REGIONS, sha, catalog)
    with monkeypatch.context() as fault:
        fault.setenv("VISION_LOCAL_HTTP", "0")
        assert owner.get(path + "/image-regions").json() == empty
    with monkeypatch.context() as fault:
        wrong_bytes = tmp_path / "incorrect.png"
        wrong_bytes.write_bytes(b"incorrect")
        fault.setattr(research, "private_file", lambda _: wrong_bytes)
        assert owner.get(path + "/original").status_code == 404
    with monkeypatch.context() as fault:
        binding = research.run_image_binding
        fault.setattr(research, "run_image_binding", lambda *args: {
            **binding(*args), "evidence_saved": "b" * 64,
        })
        assert owner.get(path + "/original").status_code == 409
        assert owner.get(path + "/image-regions").json() == empty
    assert owner.get(path + "/original").content == original.content
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM vision_research_runs WHERE record_id=:id"),
                            {"id": uuid.UUID(record)}).scalar_one() == 2
    with TestClient(app, headers=ORIGIN) as other:
        assert other.get(path + "/original").status_code == 401
        assert other.get(path + "/image-regions").status_code == 401
        login(other, accounts["b"])
        assert other.get(path + "/original").status_code == 404
        assert other.get(path + "/image-regions").status_code == 404
    assert owner.get(path).json() == run_before
    assert report(owner, path, accounts["a"]["revisions"][0]) == fixed_before
    assert owner.get(later_path + "/draft").json() == draft_before
