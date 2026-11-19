import uuid

import pytest
from fastapi.testclient import TestClient

from medical_vision_api import grounded_followups as g
from medical_vision_api.config import Settings
from medical_vision_api.main import create_app


@pytest.mark.parametrize("endpoint", ["", "/recovery", "/diagnostic-retest"])
@pytest.mark.parametrize(
    "configuration",
    ["default", "accidental_enable", "valid_manifest", "legacy_total_off"],
)
def test_production_never_sends_v19(monkeypatch, endpoint, configuration):
    calls = []
    monkeypatch.setattr(g, "send", lambda *a, **k: calls.append(True))
    if configuration != "default":
        monkeypatch.setenv("VISION_V19_ENABLE_REAL", "1")
    if configuration == "legacy_total_off":
        monkeypatch.setenv("VISION_EXPLANATION_ENABLED", "0")
    # Even an externally approved exact manifest cannot grant app-level capability.
    monkeypatch.setattr(
        g, "authorized_digest", lambda _: configuration == "valid_manifest"
    )
    app = create_app(Settings("postgresql+psycopg://unused"), run_check_worker=False)
    c = TestClient(app)
    response = c.post(
        f"/api/research-runs/{uuid.uuid4()}/grounded-followups{endpoint}", json={}
    )
    assert response.status_code == 403
    assert calls == []
    assert app.state.allow_v19_trials is False


def test_clone_capability_must_be_explicit_python_boolean():
    for value, expected in [(True, True), (False, False), ("true", False)]:
        app = create_app(
            Settings("postgresql+psycopg://unused"),
            run_check_worker=False,
            allow_v19_trials=value,
        )
        assert app.state.allow_v19_trials is expected
