import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from medical_vision_api.identity import require_origin, valid_trusted_origin


@pytest.mark.parametrize("origin,local", [
    ("http://127.0.0.1:15173", "1"), ("http://127.0.0.1:15179", "1"),
    ("http://127.0.0.1:1", "1"), ("http://127.0.0.1:65535", "1"),
    ("https://vision.example.test", "0"), ("https://vision.example.test:8443", ""),
])
def test_explicit_trusted_sites(origin, local):
    assert valid_trusted_origin(origin, local)


@pytest.mark.parametrize("origin", [
    "http://localhost:15179", "http://127.0.0.2:15179", "http://evil.test:15179",
    "http://127.0.0.1", "http://127.0.0.1:0", "http://127.0.0.1:65536",
    "http://127.0.0.1:abc", "http://127.0.0.1:15179/", "http://127.0.0.1:15179/path",
    "http://127.0.0.1:15179?query=1", "http://127.0.0.1:15179#fragment",
    "http://user@127.0.0.1:15179", "http://user:pass@127.0.0.1:15179",
    "https://user@site.test", "https://site.test/path", "https://site.test?x=1",
    "https://site.test#fragment", "https://site.test:0", "https://site.test:99999",
    "http://127.0.0.1:15179\n", "http://127.0.0.1:15179.evil.test", "",
])
def test_rejects_untrusted_url_forms(origin):
    assert not valid_trusted_origin(origin, "1")


def test_local_flag_required_and_incoming_origin_exact(monkeypatch):
    origin = "http://127.0.0.1:15179"
    assert not valid_trusted_origin(origin, "0")
    assert not valid_trusted_origin(origin, "")
    assert not valid_trusted_origin(origin, "true")
    monkeypatch.setenv("VISION_LOCAL_HTTP", "1")
    monkeypatch.setenv("VISION_TRUSTED_ORIGIN", origin)
    app = FastAPI()
    @app.post("/write")
    def write(request: Request):
        require_origin(request)
        return {"ok": True}
    client = TestClient(app)
    assert client.post("/write", headers={"Origin": origin}).status_code == 200
    for invalid in ["http://127.0.0.1:15173", "https://evil.test", "null", ""]:
        assert client.post("/write", headers={"Origin": invalid}).status_code == 403
