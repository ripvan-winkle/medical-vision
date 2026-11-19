"""The ordinary local app processes confirmed uploads with its real worker."""

import hashlib
import json
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text
from sqlalchemy.engine import make_url
from test_records_v17 import ORIGIN, key, login

from medical_vision_api import main, ordinary, research
from medical_vision_api.cv_contract import MODEL_VERSION, PREPROCESSING_VERSION
from medical_vision_api.knowledge_library import register
from medical_vision_api.sample_provenance import REGISTERED_SAMPLE_HASHES

ROOT = Path(__file__).resolve().parents[3]


def read_report(client, path, revision):
    attempts = f"{path}/revisions/{revision}/report/attempts"
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        items = client.get(attempts).json()["items"]
        if items and items[0]["status"] == "completed":
            response = client.get(f"{attempts}/{items[0]['id']}/snapshot")
            assert response.status_code == 200, response.text
            return response.json()
        assert not items or items[0]["status"] in ("queued", "running"), items
        time.sleep(0.15)
    pytest.fail("formal Check did not complete")


def test_ordinary_uploads_with_real_cv_recovery_and_frozen_teaching_material(monkeypatch):
    fixture = os.environ.get("VISION_V17_FIXTURE_DIR")
    if not fixture:
        pytest.skip("dedicated PG15641 required")
    address = make_url(os.environ["VISION_DATABASE_URL"])
    assert (address.host, address.port, address.database) == ("127.0.0.1", 15641, "vision_app")
    assert os.environ["VISION_LOCAL_HTTP"] == "1"
    for name in ("VISION_V03_CV_PYTHON", "VISION_V03_CV_MANIFEST", "VISION_V03_CV_WEIGHTS"):
        if not os.environ.get(name) or not Path(os.environ[name]).is_file():
            pytest.fail(f"approved local CV dependency missing: {name}")
    for flag in ("VISION_V03_TEST_IMAGE_HASHES", "VISION_V03_TEST_FAIL_STAGE"):
        monkeypatch.delenv(flag, raising=False)
    accounts = json.loads((Path(fixture) / "accounts.json").read_text())
    approved = (ROOT / "data/samples/approved/sample-1.png").read_bytes()
    assert hashlib.sha256(approved).hexdigest() == REGISTERED_SAMPLE_HASHES["sample-1"][1]
    jpeg = BytesIO()
    with Image.open(BytesIO(approved)) as image:
        image.convert("RGB").save(jpeg, format="JPEG", quality=90)
    formats = {"PNG": approved, "JPEG": jpeg.getvalue()}
    send = httpx.Client.send

    def only_local(client, request, **kwargs):
        assert request.url.host == "testserver"
        return send(client, request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", only_local)
    monkeypatch.setattr(main, "recover_orphans", lambda _: None)
    monkeypatch.setattr(research, "run_cv", research.run_cv)
    app = ordinary.create_ordinary_app()
    proof = []

    with TestClient(app, headers=ORIGIN) as owner, TestClient(app, headers=ORIGIN) as observer:
        login(owner, accounts["a"])
        login(observer, accounts["a"])
        engine = app.state.engine
        old_path = f"/api/research-runs/{accounts['a']['runs'][0]}"
        old_revision = accounts["a"]["revisions"][0]
        old_run = owner.get(old_path).json()
        old_version = owner.get(f"{old_path}/revisions/{old_revision}").json()

        def stage(data, name):
            return owner.post("/api/image-inputs", files={"file": (name, data, "application/octet-stream")})

        def counts():
            with engine.connect() as conn:
                return conn.execute(text("""
                    SELECT (SELECT count(*) FROM vision_image_inputs),
                           (SELECT count(*) FROM vision_image_records),
                           (SELECT count(*) FROM vision_research_runs)
                """)).one()

        before = counts()
        invalid = stage(b"broken file", "damaged.png")
        assert invalid.status_code == 400 and "图片损坏" in invalid.json()["detail"]
        assert counts() == before
        pending = stage(approved, "preview.png").json()["id"]
        assert counts() == (before[0] + 1, *before[1:])
        privacy = TestClient(app, headers=ORIGIN)
        login(privacy, accounts["b"])
        assert privacy.delete(f"/api/image-inputs/{pending}").status_code == 404
        assert owner.delete(f"/api/image-inputs/{pending}").status_code == 200
        assert owner.get(f"/api/image-inputs/{pending}/image").status_code == 404
        assert owner.post(f"/api/image-inputs/{pending}/confirm", json={"confirmed": True}).status_code == 404
        assert counts() == before
        privacy.close()

        def save(path, note, parent=None, summary=None):
            head = owner.get(path + "/revision-head").json()
            body = {
                "base_revision_id": parent, "source_digest": head["source_digest"],
                "items": head["content"]["items"] if head["content"] else {
                    f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)
                },
                "note": note,
            }
            if summary is not None:
                body["summary"] = summary
            response = owner.post(path + "/revisions", json=body, headers=key())
            assert response.status_code == 201, response.text
            return response.json()["revision"]["id"], head["source_digest"]

        for fmt, data in formats.items():
            suffix = "png" if fmt == "PNG" else "jpg"
            staged = stage(data, f"approved.{suffix}")
            assert staged.status_code == 200, staged.text
            uri = f"/api/image-inputs/{staged.json()['id']}"
            details = owner.get(uri).json()
            assert details["source_kind"] == "upload" and details["source_label"] == "上传图片"
            assert details["input_sha256"] == hashlib.sha256(data).hexdigest()
            assert "sample_learning" not in details and details["view_evidence"] == "未知"
            assert owner.post(uri + "/confirm", json={"confirmed": False}).status_code == 400
            confirms = [owner.post(uri + "/confirm", json={"confirmed": True}) for _ in range(2)]
            assert all(response.status_code == 200 for response in confirms)
            assert confirms[0].json() == confirms[1].json()
            assert owner.delete(uri).status_code == 409
            record = confirms[0].json()["id"]
            start = f"/api/image-records/{record}/run"

            if fmt == "JPEG":
                entered, resume = Event(), Event()
                initial_stage = research.run_stage
                count = Counter()

                def explain_after_wait(name, row, prior, *, count=count, entered=entered, resume=resume,
                                       initial_stage=initial_stage, **kwargs):
                    count[name] += 1
                    if name == "explanation" and count[name] == 1:
                        entered.set()
                        assert resume.wait(30)
                        raise research.StageFailure("explanation_timeout")
                    return initial_stage(name, row, prior, **kwargs)

                with monkeypatch.context() as fault, ThreadPoolExecutor(max_workers=1) as pool:
                    fault.setattr(research, "run_stage", explain_after_wait)
                    continuing = pool.submit(owner.post, start)
                    try:
                        assert entered.wait(30), "real CV did not reach explanation"
                        run = observer.get(start).json()["id"]
                        path = f"/api/research-runs/{run}"
                        partial = observer.get(path).json()
                        assert partial["status"] == "running" and partial["stages"][3]["status"] == "running"
                        assert len(partial["evidence"]["items"]) == 5
                        assert partial["result_overview"]["available"] == 5
                        assert observer.post(start).json()["id"] == run
                    finally:
                        resume.set()
                    assert continuing.result(timeout=10).json()["id"] == run
                    failed = owner.get(path).json()
                    assert failed["status"] == "failed" and failed["stages"][3]["error_code"] == "explanation_timeout"
                    assert failed["evidence"] == partial["evidence"]
                    operation = key()
                    assert owner.post(path + "/retry", headers=operation).json() == {"id": run}
                    assert owner.post(path + "/retry", headers=operation).json() == {"id": run}
                    assert count == {"prepare": 1, "cv": 1, "evidence": 1, "explanation": 2, "check": 1}
            else:
                started = owner.post(start)
                assert started.status_code == 200, started.text
                run = started.json()["id"]
                path = f"/api/research-runs/{run}"

            result = owner.get(path).json()
            assert result["status"] == "succeeded" and all(s["status"] == "succeeded" for s in result["stages"])
            evidence = result["evidence"]
            assert evidence["is_synthetic"] is False and len(evidence["items"]) == 5
            assert (evidence["model_version"], evidence["preprocessing_version"]) == (MODEL_VERSION, PREPROCESSING_VERSION)
            assert result["result_overview"]["sample"] is None and "sample_learning" not in result
            assert result["stages"][3]["result"]["source"] == "local_rules"
            revision, body_digest = save(path, f"{fmt} 本机研究验收")
            frozen = read_report(owner, path, revision)
            assert frozen["revision"]["source"]["source_kind"] == "upload"
            assert frozen["revision"]["source"]["result_overview"] == result["result_overview"]
            assert frozen["check"]["status"] == "completed"
            proof.append({
                "format": fmt, "record": record, "run": run, "model": MODEL_VERSION, "revision": revision,
                "check": frozen["check"]["id"], "scores": [item["score"] for item in evidence["items"]],
            })

        teaching = {
            "knowledge_id": "K926", "label": "隔离合成教学资料", "corpus_version": "v26-fixture",
            "concept": {"text": "合成词条，用于验证引用能否随正式版本冻结。"},
            "excerpt": {"text": "这是一条合成教学资料，无对应临床结论。"},
            "limitation": "仅用于产品验证。",
            "source": {"title": "隔离合成教学材料", "organization": "测试夹具", "location": "第 1 段",
                       "version": "1", "url": "https://example.org/v26-fixture"},
            "license": {"name": "测试许可", "url": "https://example.org/v26-fixture-license"},
        }
        with engine.begin() as conn:
            version = register(conn, teaching)
        library = "/api/knowledge-library"
        found = owner.get(library + "/search", params={"q": teaching["label"]}).json()
        assert found["items"][0]["version"] == version
        entry = owner.post(f"{library}/entries/K926/{version}/open").json()
        assert entry["excerpt"] == teaching["excerpt"]
        cited = owner.post(path + "/summary-sources", json={
            "kind": "knowledge", "base": "machine", "body_key": "machine:" + body_digest,
            "reference": "K926", "display_sha256": version, "knowledge_mode": "library",
        })
        assert cited.status_code == 200, cited.text
        with_teaching, _ = save(path, "隔离教学资料引用", revision, [cited.json()["source"]])
        supplemented = read_report(owner, path, with_teaching)
        summary = supplemented["revision"]["content"]["summary"]
        assert summary[0]["knowledge_refs"][0]["entry"]["excerpt"] == teaching["excerpt"]
        assert read_report(owner, path, revision) == frozen
        assert owner.get(old_path).json() == old_run
        assert owner.get(f"{old_path}/revisions/{old_revision}").json() == old_version
    if output := os.environ.get("VISION_V26_PROOF_FILE"):
        Path(output).write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n")
