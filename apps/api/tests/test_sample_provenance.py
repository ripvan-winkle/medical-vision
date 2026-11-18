"""Contract tests for evidence-linked sample processing descriptions."""

import hashlib
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from medical_vision_api import image_routes, sample_provenance


def test_registered_pairs_are_traceable_to_v02_sample_record():
    doc = Path(__file__).resolve().parents[3] / "docs/versions/v0.2-samples.md"
    source = doc.read_text()
    assert "解码后重新编码为 RGB PNG，移除文件元数据" in source
    assert set(sample_provenance.REGISTERED_SAMPLE_HASHES) == {
        f"sample-{n}" for n in range(1, 6)
    }
    for original, approved in sample_provenance.REGISTERED_SAMPLE_HASHES.values():
        assert original in source and approved in source


@pytest.mark.parametrize("identity", [{}, {"id": None}, {"id": 1}, {"id": ["sample-1"]}])
def test_invalid_sample_id_does_not_infer_registered_processing(identity):
    original, approved = sample_provenance.REGISTERED_SAMPLE_HASHES["sample-1"]
    item = {"input_sha256": original, "sha256": approved, **identity}

    assert sample_provenance.processing_for_sample(item) == "未记录"


def test_default_manifest_shape_uses_only_matched_processing(tmp_path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    entries, registered = [], {}
    for n in range(1, 6):
        image = tmp_path / f"sample-{n}.png"
        Image.new("RGB", (8 + n, 7), (n, 0, 0)).save(image)
        approved = hashlib.sha256(image.read_bytes()).hexdigest()
        original = hashlib.sha256(f"source-{n}".encode()).hexdigest()
        entries.append({"id": f"sample-{n}", "label": f"合成 {n}", "approved": True, "path": image.name, "sha256": approved, "input_sha256": original, "view_evidence": "未知（合成）"})
        registered[f"sample-{n}"] = (original, approved)
    manifest.write_text(json.dumps(entries, ensure_ascii=False))
    monkeypatch.setattr(image_routes, "LOCAL_SAMPLE_MANIFEST", manifest)
    monkeypatch.setattr(sample_provenance, "REGISTERED_SAMPLE_HASHES", registered)
    monkeypatch.setenv("VISION_LOCAL_HTTP", "1")
    monkeypatch.delenv("VISION_SAMPLE_MANIFEST", raising=False)
    monkeypatch.setattr(image_routes, "current", lambda request: {"id": "owner"})
    app = FastAPI()
    app.include_router(image_routes.router)
    with TestClient(app) as client:
        result = client.get("/api/samples")
        assert result.status_code == 200
        assert len(result.json()) == 5
        for entry in result.json():
            assert entry["available"] is True
            assert entry["processing"] == sample_provenance.REGISTERED_SAMPLE_PROCESSING
            assert entry["view_evidence"] == "未知（合成）"
            assert "path" not in entry
        entries[0]["input_sha256"] = "0" * 64
        entries[1]["id"], entries[2]["id"] = entries[2]["id"], entries[1]["id"]
        manifest.write_text(json.dumps(entries, ensure_ascii=False))
        unknown = client.get("/api/samples").json()
        assert [item["processing"] for item in unknown[:3]] == ["未记录"] * 3
        assert all(item["available"] for item in unknown)
        assert all("path" not in item for item in unknown)


def test_learning_requires_the_registered_image_identity():
    from medical_vision_api.sample_learning import (
        for_registered_sample,
        for_sample_input,
    )

    source, approved = sample_provenance.REGISTERED_SAMPLE_HASHES["sample-1"]
    lesson = for_registered_sample("sample-1", source, approved)
    assert lesson is not None
    assert lesson["source_entry"] == "00012188_000.png"
    assert lesson["source_labels"] == [
        {"name": "Pleural_Thickening", "meaning": "胸膜增厚", "reference": None}
    ]
    assert for_registered_sample("sample-1", "wrong", approved) is None
    assert for_registered_sample("sample-2", source, approved) is None
    assert for_sample_input("upload", approved) is None
    assert for_sample_input("sample", approved) == lesson
