import hashlib
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from medical_vision_api import cv_contract, image_routes


@pytest.fixture
def client(monkeypatch):
    row = {
        "source_kind": "upload",
        "source_label": "上传图片",
        "view_evidence": "未知",
        "width": 2,
        "height": 2,
        "input_sha256": "a",
        "saved_sha256": "b",
    }
    monkeypatch.setattr(image_routes, "owned_input", lambda request, uid: row)
    for key in cv_contract.CONFIG_KEYS:
        monkeypatch.delenv(key, raising=False)
    app = FastAPI()
    app.include_router(image_routes.router)
    with TestClient(app) as value:
        yield value


def test_configuration_summary_missing_and_partial(client, monkeypatch):
    url = "/api/image-inputs/00000000-0000-0000-0000-000000000001"
    for value in (None, "/secret/path/not-disclosed"):
        if value:
            monkeypatch.setenv(cv_contract.CONFIG_KEYS[0], value)
        response = client.get(url)
        result = response.json()["research_settings"]
        assert result["cv_status"] == "missing"
        assert result["cv_model_version"] is None
        assert result["cv_preprocessing_version"] is None
        assert value is None or value not in response.text


def test_candidate_is_pinned_manifest_metadata_only(client, monkeypatch, tmp_path):
    executable = tmp_path / "python-sentinel"
    manifest = tmp_path / "manifest.json"
    weights = tmp_path / "secret-weights-sentinel"
    executable.write_text("not an executable model")
    executable.chmod(0o700)
    manifest.write_bytes(b"synthetic fixed manifest metadata")
    weights.write_bytes(b"never read weight sentinel")
    monkeypatch.setattr(
        cv_contract,
        "MANIFEST_SHA256",
        hashlib.sha256(manifest.read_bytes()).hexdigest(),
    )
    for key, path in zip(
        cv_contract.CONFIG_KEYS, (executable, manifest, weights), strict=True
    ):
        monkeypatch.setenv(key, str(path))
    real_open = os.open
    opened = []

    def guarded_open(path, *args, **kwargs):
        opened.append(str(path))
        assert Path(path) != weights, "weight file was opened"
        return real_open(path, *args, **kwargs)

    with (
        patch("os.open", side_effect=guarded_open),
        patch("subprocess.Popen", side_effect=AssertionError("process started")),
    ):
        response = client.get("/api/image-inputs/00000000-0000-0000-0000-000000000001")
    settings = response.json()["research_settings"]
    assert settings["cv_status"] == "candidate"
    assert settings["cv_configured"] is True
    assert settings["cv_model_version"] == cv_contract.MODEL_VERSION
    assert settings["cv_preprocessing_version"] == cv_contract.PREPROCESSING_VERSION
    assert str(manifest) in opened and str(weights) not in opened
    assert all(str(p) not in response.text for p in (executable, manifest, weights))
    assert "never read weight sentinel" not in response.text


def test_invalid_configuration_never_returns_untrusted_candidate(
    client, monkeypatch, tmp_path
):
    executable = tmp_path / "python-secret"
    manifest = tmp_path / "manifest-secret"
    weights = tmp_path / "weights-secret"
    for path in (executable, manifest, weights):
        path.write_text("PRIVATE_URL_KEY_DO_NOT_ECHO")
    executable.chmod(0o700)
    for key, path in zip(
        cv_contract.CONFIG_KEYS, (executable, manifest, weights), strict=True
    ):
        monkeypatch.setenv(key, str(path))
    url = "/api/image-inputs/00000000-0000-0000-0000-000000000001"
    # Existing file paths are not evidence that a manifest or weights are valid.
    response = client.get(url)
    settings = response.json()["research_settings"]
    assert settings["cv_configured"] is True
    assert settings["cv_status"] == "invalid"
    assert settings["cv_model_version"] is None
    assert "PRIVATE_URL_KEY_DO_NOT_ECHO" not in response.text
    assert all(str(p) not in response.text for p in (executable, manifest, weights))
    monkeypatch.setenv(cv_contract.CONFIG_KEYS[1], str(weights))
    with patch("os.open", side_effect=AssertionError("weight alias opened")):
        response = client.get(url)
    assert response.json()["research_settings"]["cv_status"] == "invalid"
    hardlink = tmp_path / "manifest-hardlink"
    os.link(weights, hardlink)
    monkeypatch.setenv(cv_contract.CONFIG_KEYS[1], str(hardlink))
    with patch("os.open", side_effect=AssertionError("weight hardlink opened")):
        response = client.get(url)
    assert response.json()["research_settings"]["cv_status"] == "invalid"
    monkeypatch.setenv(cv_contract.CONFIG_KEYS[1], "relative-secret")
    response = client.get(url)
    assert response.json()["research_settings"]["cv_status"] == "invalid"
    assert "relative-secret" not in response.text


def test_non_executable_and_venv_symlink(client, monkeypatch, tmp_path):
    executable = tmp_path / "python"
    executable.write_text("synthetic executable")
    manifest = tmp_path / "manifest"
    manifest.write_bytes(b"synthetic manifest")
    weights = tmp_path / "weights"
    weights.write_bytes(b"sentinel")
    monkeypatch.setattr(
        cv_contract,
        "MANIFEST_SHA256",
        hashlib.sha256(manifest.read_bytes()).hexdigest(),
    )
    for key, path in zip(
        cv_contract.CONFIG_KEYS, (executable, manifest, weights), strict=True
    ):
        monkeypatch.setenv(key, str(path))
    url = "/api/image-inputs/00000000-0000-0000-0000-000000000001"
    result = client.get(url).json()["research_settings"]
    assert result["cv_configured"] is True
    assert result["cv_status"] == "invalid"
    executable.chmod(0o700)
    link = tmp_path / "venv-python"
    link.symlink_to(executable)
    monkeypatch.setenv(cv_contract.CONFIG_KEYS[0], str(link))
    assert client.get(url).json()["research_settings"]["cv_status"] == "candidate"


def test_public_identifiers_match_isolated_worker_without_importing_it():
    import ast

    worker = Path(__file__).resolve().parents[3] / "scripts/probes/v03/cv_worker.py"
    tree = ast.parse(worker.read_text())
    assignments = {
        node.targets[0].id: node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Constant)
    }
    assert assignments["MANIFEST_SHA"] == cv_contract.MANIFEST_SHA256
    run = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "run_cv"
    )
    result = next(node.value for node in ast.walk(run) if isinstance(node, ast.Return))
    assert isinstance(result, ast.Dict)
    fields = {
        key.value: value.value
        for key, value in zip(result.keys, result.values, strict=True)
        if isinstance(key, ast.Constant) and isinstance(value, ast.Constant)
    }
    assert fields["model"] == cv_contract.MODEL_VERSION
    assert fields["preprocessing"] == cv_contract.PREPROCESSING_VERSION
