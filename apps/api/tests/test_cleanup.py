from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

from medical_vision_api import image_routes


def test_failed_cleanup_preserves_database_entry_for_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    key = "a" * 32
    path = tmp_path / (key + ".png")
    path.write_bytes(b"old")
    deleted = []

    class Conn:
        def execute(self, statement, params=None):
            sql = str(statement)
            if "to_regclass" in sql:
                return SimpleNamespace(scalar_one=lambda: "vision_image_inputs")
            if sql.startswith("SELECT i.id"):
                return SimpleNamespace(
                    mappings=lambda: SimpleNamespace(
                        all=lambda: [{"id": "id", "storage_key": key}]
                    )
                )
            if sql.startswith("DELETE"):
                deleted.append(params["id"])

    engine = SimpleNamespace(begin=lambda: nullcontext(Conn()))
    original = Path.unlink

    def fail(self, *args, **kwargs):
        if self == path:
            raise OSError("storage unavailable")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail)
    assert image_routes.cleanup_expired(engine) == 0
    assert not deleted and path.exists()
    monkeypatch.setattr(Path, "unlink", original)
    assert image_routes.cleanup_expired(engine) == 1
    assert deleted == ["id"] and not path.exists()
