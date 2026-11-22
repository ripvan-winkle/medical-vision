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


def test_all_five_catalog_questions_match_confirmation_and_the_bound_overview(tmp_path, monkeypatch):
    from medical_vision_api import sample_learning
    from medical_vision_api.result_overview import result_overview
    from medical_vision_api.run_contract import evidence_items
    from medical_vision_api.sample_learning import SAMPLES, for_registered_sample

    entries, registered = [], {}
    for index, sample_id in enumerate(SAMPLES, 1):
        approved = tmp_path / f"{sample_id}.png"
        Image.new("RGB", (8 + index, 7), (index, 0, 0)).save(approved)
        saved = hashlib.sha256(approved.read_bytes()).hexdigest()
        source = hashlib.sha256(f"original-{sample_id}".encode()).hexdigest()
        registered[sample_id] = (source, saved)
        entries.append({
            "id": sample_id, "label": sample_id, "path": str(approved), "approved": True,
            "sha256": saved, "input_sha256": source, "view_evidence": "PA",
        })
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(entries, ensure_ascii=False))
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(manifest))
    monkeypatch.setattr(sample_learning, "REGISTERED_SAMPLE_HASHES", registered)
    monkeypatch.setattr(image_routes, "current", lambda request: {"id": "owner"})
    row = {
        "source_kind": "sample", "source_label": "样例", "view_evidence": "PA",
        "width": 1024, "height": 1024, "input_sha256": "", "saved_sha256": "",
    }
    monkeypatch.setattr(image_routes, "owned_input", lambda *args: row)
    app = FastAPI()
    app.include_router(image_routes.router)
    details_url = "/api/image-inputs/00000000-0000-0000-0000-000000000001"
    evidence = {"items": evidence_items([0.6, 0.05, 0.69, 0.93, 0.83]), "is_synthetic": False}

    with TestClient(app) as client:
        catalog = client.get("/api/samples").json()
        assert {entry["id"] for entry in catalog} == set(SAMPLES)
        for entry in catalog:
            sample_id = entry["id"]
            source, saved = registered[sample_id]
            expected = for_registered_sample(sample_id, source, saved)
            assert entry["available"] and entry["sample_learning"] == expected
            assert entry["sample_learning"]["source_entry"] == SAMPLES[sample_id][0]
            row["input_sha256"] = saved
            assert client.get(details_url).json()["sample_learning"] == expected
            overview = result_overview("run", "sample", {**evidence, "input_sha256": saved})
            assert overview["sample"] == expected
            assert overview["sentences"][-1]["text"] == expected["question"]

        same_bytes = {**evidence, "input_sha256": registered["sample-2"][1]}
        sample = result_overview("run", "sample", same_bytes)
        assert sample["sample"]["source_labels"] == [
            {"name": "Atelectasis", "meaning": "肺不张", "reference": "E1"},
            {"name": "Effusion", "meaning": "胸腔积液", "reference": "E3"},
            {"name": "Pleural_Thickening", "meaning": "胸膜增厚", "reference": None},
        ]
        row.update(source_kind="upload", input_sha256=same_bytes["input_sha256"])
        assert "sample_learning" not in client.get(details_url).json()
        upload = result_overview("run", "upload", same_bytes)
        assert upload["sample"] is None
        assert "annotation" not in {sentence["id"] for sentence in upload["sentences"]}

        replacement = tmp_path / "unregistered.png"
        Image.new("RGB", (8, 7), "orange").save(replacement)
        changed = next(item for item in entries if item["id"] == "sample-2")
        replacement_hash = hashlib.sha256(replacement.read_bytes()).hexdigest()
        changed.update(path=str(replacement), sha256=replacement_hash)
        manifest.write_text(json.dumps(entries, ensure_ascii=False))
        row.update(source_kind="sample", input_sha256=replacement_hash)
        changed_card = next(item for item in client.get("/api/samples").json() if item["id"] == "sample-2")
        assert changed_card["available"] and "sample_learning" not in changed_card
        assert "sample_learning" not in client.get(details_url).json()
        assert result_overview("run", "sample", {**evidence, "input_sha256": replacement_hash})["sample"] is None
