"""Frozen local questions and the real request route with an offline transport."""

import json
import os
from pathlib import Path

import httpx
from sqlalchemy import text
from test_records_v17 import context, key, report  # noqa: F401
from test_v19_grounded_service import ENDPOINT, FAKE_KEY, response_body

from medical_vision_api import grounded_followups, research
from medical_vision_api import v19_grounded_service as service
from medical_vision_api.cv_contract import MODEL_VERSION
from medical_vision_api.v19_grounded_contract import CASES

ROOT = Path(__file__).resolve().parents[3]
SCORES = [0.39856261014938354, 0.0031680383253842592, 0.3889716565608978, 0.6576030254364014, 0.654541015625]


def test_frozen_questions_and_offline_delivery(context, monkeypatch):  # noqa: F811
    client, accounts, app, engine = context
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(ROOT / "data/samples/approved/manifest.json"))
    original_stage = research.run_stage

    def stage(name, row, prior, **kwargs):
        if name == "cv":
            return {"scores": SCORES, "model": MODEL_VERSION, "preprocessing": "v27-offline-fixture"}
        return original_stage(name, row, prior, **kwargs)

    monkeypatch.setattr(research, "run_stage", stage)
    old_run = f"/api/research-runs/{accounts['a']['runs'][0]}"
    old_revision = accounts["a"]["revisions"][0]
    old_report = report(client, old_run, old_revision)
    proof = []
    runs = {}
    expected = [
        (["E4"], "固定五个标签"), (["E4"], "0.6576"), (["E1", "E3"], "0.3890"),
        ([], "留出清单"), ([], "不会关闭"), (["E1"], "低分"), ([], "浸润影"),
        (["E1", "K1"], "0.3986"), (["E3"], "核对浸润影"), ([], "无法证明"),
    ]
    for case, (refs, clause) in zip(CASES, expected, strict=True):
        sample = CASES[case]["sample_id"]
        question = CASES[case]["question"]
        if sample not in runs:
            staged = client.post("/api/image-inputs", data={"sample_id": sample})
            assert staged.status_code == 200, staged.text
            confirmed = client.post(f"/api/image-inputs/{staged.json()['id']}/confirm", json={"confirmed": True})
            assert confirmed.status_code == 200
            started = client.post(f"/api/image-records/{confirmed.json()['id']}/run")
            assert started.status_code == 200, started.text
            runs[sample] = f"/api/research-runs/{started.json()['id']}"
        local = runs[sample] + "/followups"
        before = client.get(local).json()
        assert question in before["sample_questions"]
        reply = client.post(local, json={"base": "machine", "body_key": before["body_key"], "question": question}, headers=key())
        assert reply.status_code == 202, reply.text
        record = client.get(local).json()["items"][-1]
        assert record["status"] == "succeeded", record
        answer = record["answer"]
        assert answer["references"] == refs and clause in answer["text"]
        assert not any(str(score) in answer["text"] for score in SCORES)
        if "K1" in refs:
            passage = client.get(local + f"/{record['id']}/knowledge/K1")
            assert passage.status_code == 200 and passage.json()["snapshot"]["entry"]["excerpt"]["text"]
        proof.append({"case": case, "sample": sample, "question": question, "answer": answer["text"], "references": refs})

    sample_one = runs["sample-1"]
    comparison_root = runs["sample-2"] + "/followups"
    comparison_scope = client.get(comparison_root).json()
    comparison = client.post(comparison_root, json={
        "base": "machine", "body_key": comparison_scope["body_key"], "reference": "E3",
        "question": "原标注与积液分数是一回事吗？",
    }, headers=key())
    assert comparison.status_code == 202
    comparisons = client.get(comparison_root).json()["items"]
    assert comparisons[:-1] == comparison_scope["items"]
    answer = comparisons[-1]["answer"]
    assert answer["references"] == ["E3"] and answer["sample_source"]["sample_id"] == "sample-2"
    assert all(clause in answer["text"] for clause in (
        "数据集原标注", "E3 积液的分数为 0.3890", "研究模型对这项标签的响应",
        "按胸腔积液对照这两个来源", "都不能作为诊断",
    ))
    live = sample_one + "/grounded-followups"
    scope = client.get(sample_one + "/followups").json()
    body_key = scope["body_key"]
    n01, n02 = [
        {"base": "machine", "body_key": body_key, "question": CASES[case]["question"]}
        for case in ("V19-N01", "V19-N02")
    ]
    preview = client.post(live + "/preview", json=n01).json()
    assert preview["authorized"] is False
    assert client.post(live, json={**n01, "request_digest": preview["request_digest"]}, headers=key()).status_code == 403
    assert client.post(live + "/preview", json=n02).status_code == 422

    allowed = set()
    monkeypatch.setattr(app.state, "allow_v19_trials", True)
    monkeypatch.setattr(grounded_followups, "authorized_digest", allowed.__contains__)
    monkeypatch.setattr(service, "authorized_digest", allowed.__contains__)
    monkeypatch.setattr(service, "configuration", lambda: (ENDPOINT, FAKE_KEY))
    monkeypatch.setattr(grounded_followups, "quality_registration", lambda *args: {"batch_id": "offline-test"})
    expected_payloads = []
    seen = []

    def transport(request):
        expected = expected_payloads[len(seen)]
        assert str(request.url) == ENDPOINT and request.content == service.encoded(expected)
        user_data = json.loads(request.content)["messages"][-1]["content"]
        for private in (str(scope["run_id"]), body_key, "00012188_000.png", FAKE_KEY):
            assert private not in user_data
        seen.append(json.loads(user_data))
        if len(seen) == 2:
            raise httpx.ReadTimeout("simulated timeout", request=request)
        return httpx.Response(200, json=response_body())

    mock = httpx.MockTransport(transport)
    # The disposable fixture forbids non-testserver HTTP. The mock has no network fallback.
    local_send = httpx.Client.send

    def dispatch(http_client, request, **kwargs):
        if http_client._transport is mock:
            return mock.handle_request(request)
        return local_send(http_client, request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", dispatch)
    monkeypatch.setattr(grounded_followups, "send", lambda payload: service.send(payload, transport=mock))
    for question in (n01, n02):
        proposal = client.post(live + "/preview", json=question).json()
        payload = proposal["payload"]
        digest = proposal["request_digest"]
        assert service.request_digest(payload) == digest and not proposal["authorized"]
        allowed.add(digest)
        expected_payloads.append(payload)
        body = {**question, "request_digest": digest}
        assert client.post(live + "/preview", json=question).json()["authorized"]
        assert client.post(live, json={**body, "body_key": "stale"}, headers=key()).status_code == 409
        created = client.post(live, json=body, headers=key())
        assert created.status_code == 202, created.text
        attempt = created.json()["id"]
        duplicate = client.post(live, json=body, headers=key()).json()
        assert duplicate["id"] == attempt and duplicate["created"] is False
        status = client.get(live).json()["items"][-1]
        assert status["id"] == attempt and "answer" not in status
        if question is n01:
            assert status["status"] == "pending_review"
            assert client.post(live + "/preview", json=n02).status_code == 422
            with engine.begin() as connection:
                connection.execute(text("UPDATE vision_grounded_followups SET status='approved' WHERE id=:id"), {"id": attempt})
        else:
            assert status["status"] == "unknown"
            assert seen[1]["prior_turn"]["question"] == n01["question"]
            assert client.get(live).json()["items"][-1] == status
    assert len(seen) == 2 and "prior_turn" not in seen[0]
    assert client.get(sample_one + "/followups").json() == scope
    assert client.get(sample_one + "/followup-sources/E4", params={"body_key": body_key}).json()["evidence"]["score"] == SCORES[3]
    assert report(client, old_run, old_revision) == old_report
    if destination := os.environ.get("VISION_V27_PROOF_FILE"):
        Path(destination).write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n")
