"""Offline v0.24 closure checks against disposable PostgreSQL."""

import uuid
from collections import Counter

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_records_v17 import ORIGIN, context, key, login, report  # noqa: F401

from medical_vision_api import research
from medical_vision_api.explainer import ExplainerConfig

HTTPX_SEND = httpx.Client.send
FIXTURE_HOST = "offline-v24.cn-beijing.maas.aliyuncs.com"


def test_recover_same_run_from_cv_and_external_timeout_offline(context, monkeypatch):  # noqa: F811
    client, accounts, app, engine = context
    old_root = f"/api/research-runs/{accounts['a']['runs'][0]}"
    old = client.get(old_root).json()
    old_report = report(client, old_root, accounts["a"]["revisions"][0])
    calls = Counter()
    stage = research.run_stage

    def stage_with_cv_failure(name, row, prior, **kwargs):
        calls[name] += 1
        if name == "cv":
            if calls[name] == 1:
                raise research.StageFailure("cv_unavailable")
            return {"scores": [0.1, 0.2, None, 0.4, 0.5], "model": "v24-offline", "preprocessing": "fixture"}
        result = stage(name, row, prior, **kwargs)
        if name == "prepare":
            # Exercise the ordinary local-rules explanation on synthetic CV values.
            return {**result, "synthetic": False}
        return result

    monkeypatch.setattr(research, "run_stage", stage_with_cv_failure)
    reanalysis = client.post(
        f"/api/image-records/{old['record_id']}/runs",
        json={"expected_run_id": accounts["a"]["second_run"], "save_operation_id": None},
        headers=key(),
    )
    assert reanalysis.status_code == 200, reanalysis.text
    run = reanalysis.json()["id"]
    root = f"/api/research-runs/{run}"
    failed = client.get(root).json()
    assert failed["status"] == "failed" and failed["evidence"] is None
    assert failed["stages"][1]["error_code"] == "cv_unavailable"
    assert client.get(old_root).json() == old

    upstream_attempts = []

    def offline_timeout(request):
        upstream_attempts.append(request.url.host)
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    transport = httpx.MockTransport(offline_timeout)
    local_send = httpx.Client.send

    def only_fixture_transport(client, request, **kwargs):
        if request.url.host != FIXTURE_HOST:
            return local_send(client, request, **kwargs)
        assert client._transport_for_url(request.url) is transport
        return HTTPX_SEND(client, request, **kwargs)

    with monkeypatch.context() as outage:
        outage.setattr(httpx.Client, "send", only_fixture_transport)
        outage.setitem(app.state._state, "explanation_service", research.ExplanationService(
            ExplainerConfig(f"https://{FIXTURE_HOST}/compatible-mode/v1", "synthetic", "synthetic"),
            authorized=True, source="test_transport", transport=transport,
        ))
        interrupted = client.post(root + "/retry", headers=key())
        assert interrupted.status_code == 200, interrupted.text
    partial = client.get(root).json()
    assert partial["status"] == "failed" and partial["stages"][3]["error_code"] == "explanation_timeout"
    assert partial["evidence"]["items"][2]["score"] is None
    local_evidence = client.get(root + "/v10-local-explanation")
    assert local_evidence.status_code == 200
    assert local_evidence.json()["source"] == "v10_local_stub"
    assert client.get(root + "/draft").status_code == 409
    assert client.post(root + "/grounded-followups", json={}).status_code == 403

    operation = key()
    assert client.post(root + "/retry", headers=operation).json() == {"id": run}
    assert client.post(root + "/retry", headers=operation).json() == {"id": run}
    recovered = client.get(root).json()
    assert recovered["status"] == "succeeded" and recovered["evidence"] == partial["evidence"]
    assert recovered["stages"][3]["result"]["source"] == "local_rules"
    assert calls == {"prepare": 1, "cv": 2, "evidence": 1, "explanation": 2, "check": 1}
    assert upstream_attempts == [FIXTURE_HOST]
    assert client.get(old_root).json() == old
    assert report(client, old_root, accounts["a"]["revisions"][0]) == old_report
    with engine.connect() as conn:
        assert conn.execute(text(
            "SELECT count(*) FROM vision_research_attempts WHERE run_id=:run"
        ), {"run": uuid.UUID(run)}).scalar_one() == 7

    question = client.post(root + "/followups", headers=key(), json={
        "base": "machine", "question": "E3 的分数是多少？",
    })
    assert question.status_code == 202, question.text
    turn = client.get(root + "/followups").json()["items"][0]
    assert turn["status"] == "succeeded" and "E3" in turn["answer"]["references"]
    assert "缺失" in turn["answer"]["text"]
    assert client.get("/api/knowledge-library/search", params={"q": "fixture-nomatch-q8v24"}).json() == {
        "status": "no_match", "items": [],
    }

    # Two independent sessions read the same base. The losing session explicitly
    # reads the new revision before syncing again.
    with TestClient(app, headers=ORIGIN) as other:
        login(other, accounts["a"])
        base = client.get(root + "/draft").json()
        assert other.get(root + "/draft").json() == base and base["draft"] is None
        draft = {
            "base": base["base"], "expected_revision": 0,
            "items": {f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)},
            "note": "隔离会话一",
        }
        first = client.put(root + "/draft", json=draft, headers=key()).json()
        assert first["outcome"] == "applied"
        second_draft = {**draft, "note": "隔离会话二"}
        loser = other.put(root + "/draft", json=second_draft, headers=key()).json()
        assert loser["outcome"] == "conflict" and loser["revision"] == first["revision"]
        updated = other.get(root + "/draft").json()["draft"]
        assert updated["content"]["note"] == draft["note"]
        resolved = other.put(root + "/draft", json={
            **second_draft, "expected_revision": updated["revision"],
        }, headers=key()).json()
        assert resolved["outcome"] == "applied"
        assert client.get(root + "/draft").json()["draft"]["content"]["note"] == second_draft["note"]
