"""Run summaries, contextual questions and frozen versions on disposable PostgreSQL."""

from pathlib import Path

import pytest
from test_records_v17 import context, key, report  # noqa: F401

from medical_vision_api import research, revisions

ROOT = Path(__file__).resolve().parents[3]


def test_overview_tracks_evidence_and_freezes_new_versions(context, monkeypatch):  # noqa: F811
    client, _, _, _ = context
    manifest = ROOT / "data/samples/approved/manifest.json"
    if not manifest.is_file():
        pytest.skip("approved sample files required")
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(manifest))
    original = research.run_stage
    score = 0.6576030254364014
    pause_explanation = True

    def stage(name, row, prior, **kwargs):
        if name == "prepare":
            return {**original(name, row, prior, **kwargs), "synthetic": False}
        if name == "cv":
            return {"scores": [0, None, 0.1, score, 0.2], "model": "fixture", "preprocessing": "fixture"}
        if name == "explanation" and pause_explanation:
            raise research.StageFailure("explanation_unavailable")
        if name == "check":
            raise research.StageFailure("stage_error")
        return original(name, row, prior, **kwargs)

    monkeypatch.setattr(research, "run_stage", stage)
    staged = client.post("/api/image-inputs", data={"sample_id": "sample-1"})
    assert staged.status_code == 200
    confirmed = client.post(
        f"/api/image-inputs/{staged.json()['id']}/confirm", json={"confirmed": True},
    )
    assert confirmed.status_code == 200
    record = confirmed.json()["id"]
    started = client.post(f"/api/image-records/{record}/run")
    assert started.status_code == 200
    run = started.json()["id"]
    path = f"/api/research-runs/{run}"
    partial = client.get(path).json()
    assert partial["status"] == "failed" and partial["stages"][3]["name"] == "explanation"
    overview = partial["result_overview"]
    assert (overview["available"], overview["total"]) == (4, 5)
    assert partial["evidence_source"] == {
        "kind": "sample",
        "label": "NIH Clinical Center · 研究样例 1",
        "matches_evidence": True,
    }
    assert overview["sample"]["source_entry"] == "00012188_000.png"
    assert "胸膜增厚" in overview["sentences"][0]["text"]
    assert "0.6576" in overview["sentences"][1]["text"]
    assert partial["evidence"]["items"][0]["score"] == 0
    pause_explanation = False
    assert client.post(path + "/retry", headers=key()).status_code == 200
    recovered = client.get(path).json()
    assert recovered["stages"][3]["status"] == "succeeded"
    assert recovered["stages"][4]["status"] == "failed"
    assert recovered["result_overview"] == overview

    conversation = client.get(path + "/followups").json()
    body_key = conversation["body_key"]
    questions = (
        {"question": "为什么原标注是胸膜增厚，气胸这一项仍有分数？", "reference": "E4"},
        {"question": "这个数的依据在哪里？"},
    )
    for question in questions:
        response = client.post(path + "/followups", json={
            "base": "machine", "body_key": body_key, **question,
        }, headers=key())
        assert response.status_code == 202
    answers = client.get(path + "/followups").json()["items"]
    assert len(answers) == 2
    for turn in answers:
        assert turn["status"] == "succeeded" and turn["answer"]["references"] == ["E4"]
        assert turn["answer"]["sample_source"] == overview["sample"]
        assert str(score) not in turn["answer"]["text"]
    why = answers[0]["answer"]["text"]
    assert why.startswith("模型对固定五个标签逐项输出，不读取数据集原标注。")
    assert why.count("诊断") == 1
    assert "0.6576" in answers[1]["answer"]["text"]
    sources = client.get(path + "/followup-sources/E4", params={"body_key": body_key}).json()
    assert sources["evidence"]["score"] == score

    def save(note, parent=None):
        head = client.get(path + "/revision-head").json()
        items = head["content"]["items"] if head["content"] else {
            f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)
        }
        response = client.post(path + "/revisions", json={
            "base_revision_id": parent, "source_digest": head["source_digest"],
            "items": items, "note": note,
        }, headers=key())
        assert response.status_code == 201, response.text
        return response.json()["revision"]["id"]

    with monkeypatch.context() as legacy:
        legacy.setattr(revisions, "result_overview", lambda *_: None)
        old = save("旧快照")
    old_report = report(client, path, old)
    assert "result_overview" not in old_report["revision"]["source"]
    new = save("新快照", old)
    frozen_report = report(client, path, new)
    assert frozen_report["revision"]["source"]["result_overview"] == overview
    assert client.get(path + f"/revisions/{new}").json()["source"]["result_overview"] == overview

    score = 0.0123
    switched = client.post(f"/api/image-records/{record}/runs", json={
        "expected_run_id": run, "save_operation_id": None,
    }, headers=key())
    assert switched.status_code == 200, switched.text
    second = switched.json()["id"]
    other = client.get(f"/api/research-runs/{second}").json()["result_overview"]
    assert second != run and other["run_id"] == second
    assert "0.0123" in other["sentences"][1]["text"]
    assert report(client, path, old) == old_report
    assert report(client, path, new) == frozen_report


def test_sample_and_upload_of_identical_bytes_keep_distinct_finding_sources(context, monkeypatch):  # noqa: F811
    client, _, _, _ = context
    manifest = ROOT / "data/samples/approved/manifest.json"
    png = manifest.with_name("sample-2.png")
    if not manifest.is_file() or not png.is_file():
        pytest.skip("approved sample files required")
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(manifest))
    original = research.run_stage
    scores = [0.5, 0.2, 0.5000000000000001, 0.9, None]

    def stage(name, row, prior, **kwargs):
        if name == "prepare":
            return {**original(name, row, prior, **kwargs), "synthetic": False}
        if name == "cv":
            return {"scores": scores, "model": "fixture", "preprocessing": "fixture"}
        return original(name, row, prior, **kwargs)

    monkeypatch.setattr(research, "run_stage", stage)

    def run(**params):
        staged = client.post("/api/image-inputs", **params).raise_for_status().json()
        record = client.post(
            f"/api/image-inputs/{staged['id']}/confirm", json={"confirmed": True}
        ).raise_for_status().json()
        started = client.post(f"/api/image-records/{record['id']}/run").raise_for_status().json()
        return client.get(f"/api/research-runs/{started['id']}").raise_for_status().json()

    sample = run(data={"sample_id": "sample-2"})
    upload = run(files={"file": ("same.png", png.read_bytes(), "image/png")})
    assert sample["evidence"]["input_sha256"] == upload["evidence"]["input_sha256"]
    assert sample["evidence"]["items"] == upload["evidence"]["items"]
    assert sample["explanation_focus"] == upload["explanation_focus"] == ["E3", "E4"]
    assert sample["explanation_selection"] == upload["explanation_selection"] == {
        "threshold": 0.5, "highest_reference": "E4", "above_threshold": ["E3", "E4"],
    }
    assert sample["evidence_source"]["kind"] == "sample" and sample["evidence_source"]["matches_evidence"]
    assert [label["name"] for label in sample["sample_learning"]["source_labels"]] == [
        "Atelectasis", "Effusion", "Pleural_Thickening",
    ]
    assert upload["evidence_source"]["kind"] == "upload" and upload["evidence_source"]["matches_evidence"]
    assert "sample_learning" not in upload and upload["result_overview"]["sample"] is None
