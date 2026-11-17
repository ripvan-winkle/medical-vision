import importlib.util
import json
import os
from pathlib import Path

import pytest

module_path = Path(__file__).with_name("v081_fixtures.py")
spec = importlib.util.spec_from_file_location("v081_fixture_module", module_path)
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def test_forbids_non_fixture_database_and_outside_paths(tmp_path, monkeypatch):
    root = tmp_path / "runtime"
    root.mkdir()
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(root / "images"))
    monkeypatch.setenv(
        "VISION_SAMPLE_MANIFEST", str(root / "samples" / "manifest.json")
    )
    for url in (
        "postgresql+psycopg://test:secret@127.0.0.1:15432/vision_app",
        "postgresql+psycopg://test:secret@remote.invalid:15490/vision_app",
    ):
        monkeypatch.setenv("VISION_DATABASE_URL", url)
        with pytest.raises(RuntimeError, match="Refusing database"):
            fixture.check_runtime(root)
    monkeypatch.setenv(
        "VISION_DATABASE_URL",
        "postgresql+psycopg://test:secret@127.0.0.1:15490/vision_app",
    )
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path / "outside"))
    with pytest.raises(RuntimeError, match="outside"):
        fixture.check_runtime(root)
    assert not (tmp_path / "outside").exists()


def test_partial_initialization_blocks_without_connecting_or_overwriting(
    tmp_path, monkeypatch
):
    root = tmp_path / "runtime"
    root.mkdir()
    monkeypatch.setenv(
        "VISION_DATABASE_URL",
        "postgresql+psycopg://test:secret@127.0.0.1:15490/vision_app",
    )
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(root / "images"))
    monkeypatch.setenv(
        "VISION_SAMPLE_MANIFEST", str(root / "samples" / "manifest.json")
    )
    pending = root / ".fixtures-pending.json"
    pending.write_text(json.dumps({"state": "initializing"}))
    original = pending.read_bytes()

    class Engine:
        def connect(self):
            raise AssertionError("partial seed must not connect to database")

        def dispose(self):
            pass

    monkeypatch.setattr(fixture, "create_engine", lambda url: Engine())
    with pytest.raises(RuntimeError, match="Partial"):
        fixture.seed(root)
    assert pending.read_bytes() == original
    assert not (root / "accounts.json").exists()


def test_sensitive_json_is_owner_only_and_atomically_published(tmp_path):
    output = tmp_path / "accounts.json"
    fixture.private_json(output, {"code": "synthetic-one-time-code"})
    assert os.stat(output).st_mode & 0o777 == 0o600
    assert json.loads(output.read_text())["code"] == "synthetic-one-time-code"
    assert not output.with_name("accounts.json.tmp").exists()
