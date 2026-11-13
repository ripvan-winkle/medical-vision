import pytest


@pytest.fixture(autouse=True)
def local_origin(monkeypatch):
    monkeypatch.setenv("VISION_TRUSTED_ORIGIN", "http://127.0.0.1:15173")
    monkeypatch.setenv("VISION_LOCAL_HTTP", "1")
