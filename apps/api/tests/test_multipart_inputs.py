import hashlib
import json
from io import BytesIO

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from medical_vision_api import image_routes


@pytest.mark.parametrize(
    "fields",
    [
        [
            ("file", ("a.png", b"png", "image/png")),
            ("file", ("b.png", b"png", "image/png")),
        ],
        [("sample_id", (None, "sample-1")), ("sample_id", (None, "sample-2"))],
        [("sample_id", (None, "sample-1")), ("file", ("a.png", b"png", "image/png"))],
    ],
)
def test_ambiguous_multipart_rejected_before_storage(fields, tmp_path, monkeypatch):
    buf = BytesIO()
    Image.new("RGB", (2, 2)).save(buf, format="PNG")
    fields = [
        (k, (v[0], buf.getvalue(), v[2])) if k == "file" else (k, v) for k, v in fields
    ]
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    monkeypatch.setattr(image_routes, "current", lambda request: {"id": "owner"})
    monkeypatch.setattr(image_routes, "require_origin", lambda request: None)
    app = FastAPI()
    app.include_router(image_routes.router)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/image-inputs", files=fields)
    assert response.status_code == 400
    assert not list(tmp_path.iterdir())


def test_sample_preview_only_serves_approved_hash_checked_image(tmp_path, monkeypatch):
    image = tmp_path / "sample.png"
    image.write_bytes(b"private-sample")
    entries = [
        {
            "id": f"sample-{i}",
            "approved": i == 1,
            "label": f"sample {i}",
            "path": str(image),
            "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
        }
        for i in range(1, 6)
    ]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(entries))
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(manifest))
    monkeypatch.setattr(image_routes, "current", lambda request: {"id": "owner"})
    app = FastAPI()
    app.include_router(image_routes.router)
    with TestClient(app) as client:
        assert client.get("/api/samples/sample-1/image").content == b"private-sample"
        assert client.get("/api/samples/sample-2/image").status_code == 404
        image.write_bytes(b"changed")
        assert client.get("/api/samples/sample-1/image").status_code == 404


def test_local_sample_catalog_defaults_to_approved_directory(tmp_path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    monkeypatch.setattr(image_routes, "LOCAL_SAMPLE_MANIFEST", manifest, raising=False)
    monkeypatch.delenv("VISION_SAMPLE_MANIFEST", raising=False)
    monkeypatch.setattr(image_routes, "current", lambda request: {"id": "owner"})
    app = FastAPI()
    app.include_router(image_routes.router)
    entries = []
    for number in range(1, 6):
        image = tmp_path / f"sample-{number}.png"
        Image.new("L", (2, 2), number).save(image)
        entries.append(
            {
                "id": f"sample-{number}",
                "approved": True,
                "label": f"sample {number}",
                "path": image.name,
                "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
            }
        )
    with TestClient(app) as client:
        assert not any(item["available"] for item in client.get("/api/samples").json())
        manifest.write_text(json.dumps(entries))
        assert all(item["available"] for item in client.get("/api/samples").json())
        for entry in entries:
            result = client.get(f"/api/samples/{entry['id']}/image")
            assert result.content == (tmp_path / entry["path"]).read_bytes()

        monkeypatch.setenv("VISION_SAMPLE_MANIFEST", "")
        assert not any(item["available"] for item in client.get("/api/samples").json())


def test_sample_metadata_is_allowlisted_and_does_not_stage(tmp_path, monkeypatch):
    image = tmp_path / "synthetic.png"
    Image.new("RGB", (4, 3)).save(image)
    entries = [{"id": f"sample-{n}", "label": f"合成样例 {n}", "approved": True, "path": str(image), "sha256": hashlib.sha256(image.read_bytes()).hexdigest(), "input_sha256": "a" * 64, "view_evidence": "未知（合成）", "internal_secret": "never-return"} for n in range(1, 6)]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(entries))
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(manifest))
    monkeypatch.setattr(image_routes, "current", lambda request: {"id": "owner"})
    app = FastAPI()
    app.include_router(image_routes.router)
    with TestClient(app) as client:
        response = client.get("/api/samples")
        assert response.status_code == 200
        assert len(response.json()) == 5
        assert response.json()[0]["view_evidence"] == "未知（合成）"
        assert response.json()[0]["processing"] == "未记录"
        assert str(image) not in response.text and "never-return" not in response.text
        assert client.get("/api/samples/sample-1/image").status_code == 200
    assert sorted(p.name for p in tmp_path.iterdir()) == ["manifest.json", "synthetic.png"]


def test_input_configuration_summary_does_not_expose_credentials(monkeypatch):
    from types import SimpleNamespace
    row = {"source_kind": "upload", "source_label": "上传图片", "view_evidence": "未知", "width": 2, "height": 2, "input_sha256": "a", "saved_sha256": "b"}
    monkeypatch.setattr(image_routes, "owned_input", lambda request, uid: row)
    monkeypatch.delenv("VISION_V03_CV_PYTHON", raising=False)
    app = FastAPI()
    app.state.explanation_service = SimpleNamespace(source="external", config=SimpleNamespace(model="test-model", api_key="SECRET", base_url="https://private.invalid"))
    app.include_router(image_routes.router)
    with TestClient(app) as client:
        result = client.get("/api/image-inputs/00000000-0000-0000-0000-000000000001")
    assert result.status_code == 200
    assert result.json()["research_settings"] == {"cv_configured": False, "cv_status": "missing", "cv_model_version": None, "cv_preprocessing_version": None, "explanation_source": "external", "explanation_provider": "aliyun-bailian-beijing", "explanation_model": "test-model"}
    assert "SECRET" not in result.text and "private.invalid" not in result.text
