import uuid
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from medical_vision_api import knowledge, ordinary, research
from medical_vision_api.cv_adapter import CVUnavailable
from medical_vision_api.run_contract import check_explanations, evidence_items
from medical_vision_api.sample_provenance import REGISTERED_SAMPLE_HASHES


def test_deterministic_scores_preserve_values_and_distinguish_zero_missing(monkeypatch):
    items = evidence_items([0, 0.123456, None, 0.4, 0.5])
    monkeypatch.delenv("VISION_V03_TEST_FAIL_STAGE", raising=False)
    args = (
        "explanation",
        {},
        {"prepare": {"synthetic": False}, "evidence": {"items": items}},
    )
    a = research.run_stage(*args)
    assert a == research.run_stage(*args)
    assert a["source"] == "local_rules"
    assert [x["score"] for x in a["items"]] == [0, 0.123456, None, 0.4, 0.5]
    assert "数值下限" in a["items"][0]["text"] and "并非缺项" in a["items"][0]["text"]
    assert "分数栏" in a["items"][1]["text"] and "缺失" in a["items"][2]["text"]
    assert all(not any(c.isdigit() for c in x["text"]) for x in a["items"])
    assert check_explanations(items, a["items"]) == []
    assert all(
        "未经校准" in x["text"] and "不代表患病概率" in x["text"] for x in a["items"]
    )


def test_catalog_five_and_failure_states(tmp_path, monkeypatch):
    monkeypatch.delenv("VISION_KNOWLEDGE_CATALOG", raising=False)
    assert [knowledge.load_entry(f"E{i}")["label"] for i in range(1, 6)] == [
        "肺不张",
        "心影增大",
        "积液",
        "气胸",
        "肿块",
    ]
    monkeypatch.setenv("VISION_KNOWLEDGE_CATALOG", "")
    with pytest.raises(knowledge.KnowledgeError, match="not_configured"):
        knowledge.load_entry("E1")
    path = tmp_path / "knowledge.json"
    path.write_text("{}")
    monkeypatch.setenv("VISION_KNOWLEDGE_CATALOG", str(path))
    with pytest.raises(knowledge.KnowledgeError, match="not_found"):
        knowledge.load_entry("E1")
    path.write_text("bad json")
    with pytest.raises(knowledge.KnowledgeError, match="read_failed"):
        knowledge.load_entry("E1")


def test_knowledge_checks_auth_and_run_ownership_before_loading(monkeypatch):
    app = FastAPI()
    app.include_router(knowledge.router)
    app.state.engine = SimpleNamespace(connect=lambda: nullcontext(None))
    uid = uuid.uuid4()
    run = uuid.uuid4()

    def current(request):
        if request.headers.get("x-test-user") == "a":
            return {"id": uid}
        raise HTTPException(401, "请登录")

    monkeypatch.setattr(knowledge, "current", current)
    monkeypatch.setattr(
        knowledge,
        "get_owned",
        lambda conn, target, owner: (
            {}
            if target == run and owner == uid
            else (_ for _ in ()).throw(HTTPException(404))
        ),
    )
    with TestClient(app) as c:
        assert c.get(f"/api/research-runs/{run}/knowledge/E1").status_code == 401
        assert (
            c.get(
                f"/api/research-runs/{uuid.uuid4()}/knowledge/E1",
                headers={"x-test-user": "a"},
            ).status_code
            == 404
        )
        assert (
            c.get(
                f"/api/research-runs/{run}/knowledge/E1", headers={"x-test-user": "a"}
            ).json()["reference"]
            == "E1"
        )


@pytest.mark.parametrize("local", ["0", "1"])
def test_ordinary_mode_preserves_sample_approval_and_limits_upload_to_local(monkeypatch, local):
    calls = []
    monkeypatch.setattr(
        ordinary.research, "run_cv", lambda row: calls.append(row) or {"test": True}
    )
    monkeypatch.setattr(ordinary, "create_app", lambda: None)
    for key in (
        "VISION_V03_TEST_IMAGE_HASHES",
        "VISION_V03_TEST_FAIL_STAGE",
        "VISION_V03_INTEGRATION_URL",
        "VISION_REVIEW_REAL",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("VISION_LOCAL_HTTP", local)
    ordinary.create_ordinary_app()
    allowed = next(iter(REGISTERED_SAMPLE_HASHES.values()))[1]
    assert ordinary.research.run_cv(
        {"source_kind": "sample", "input_sha256": allowed}
    ) == {"test": True}
    upload = {"source_kind": "upload", "input_sha256": "0" * 64}
    if local == "1":
        assert ordinary.research.run_cv(upload) == {"test": True}
    else:
        with pytest.raises(CVUnavailable):
            ordinary.research.run_cv(upload)
    with pytest.raises(CVUnavailable):
        ordinary.research.run_cv({"source_kind": "sample", "input_sha256": "0" * 64})
    assert len(calls) == (2 if local == "1" else 1)


@pytest.mark.parametrize(
    "key",
    [
        "VISION_V03_TEST_IMAGE_HASHES",
        "VISION_V03_TEST_FAIL_STAGE",
        "VISION_V03_INTEGRATION_URL",
        "VISION_REVIEW_REAL",
    ],
)
def test_ordinary_mode_rejects_acceptance_flags(monkeypatch, key):
    monkeypatch.setenv(key, "test-only")
    with pytest.raises(ValueError, match="rejects acceptance"):
        ordinary.create_ordinary_app()
