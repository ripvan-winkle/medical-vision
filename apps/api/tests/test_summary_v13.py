"""Offline follow-ups: dedicated disposable PG and synthetic images only."""

import hashlib
import io
import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api import research
from medical_vision_api.config import Settings
from medical_vision_api.followup_rules import answer_question
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app
from medical_vision_api.manage import apply_migrations
from medical_vision_api.run_contract import evidence_items

ROOT = Path(__file__).resolve().parents[3]
ORIGIN = {"Origin": "http://127.0.0.1:15173"}
SCORES = [0.124857, 0.3, None, 0.7, 0.9]


def test_local_boundary_and_focus():
    evidence = evidence_items(SCORES)
    first = answer_question("E1 来源是什么", evidence, None, "synthetic")
    assert first["references"] == ["E1"] and "0.1249" in first["text"] and "0.124857" not in first["text"]
    second = answer_question(
        "这个分数意味着什么", evidence, first["focus"], "synthetic"
    )
    assert second["focus"] == "E1" and "未经校准" in second["text"]
    assert (
        "超出" in answer_question("E1 可以确诊吗", evidence, None, "synthetic")["text"]
    )
    assert (
        "超出" in answer_question("肺不张如何治疗", evidence, None, "synthetic")["text"]
    )
    assert (
        answer_question("E99 是什么", evidence, "E1", "synthetic")["references"] == []
    )
    assert "缺失" in answer_question("E3 分数", evidence, None, "synthetic")["text"]
    assert "侧别" in answer_question("侧别是什么", evidence, "E1", "synthetic")["text"]


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    url = os.environ.get("VISION_V13_TEST_URL")
    if not url:
        pytest.skip("requires isolated synthetic PG")
    db = make_url(url)
    assert (db.host, db.port, db.database) == ("127.0.0.1", 15601, "vision_v13_mock")
    engine = create_engine(url)
    with engine.begin() as conn:
        assert (
            conn.execute(text("SELECT marker FROM vision_v13_mock_marker")).scalar_one()
            == os.environ["VISION_V13_TEST_MARKER"]
        )
        apply_migrations(conn, ROOT / "apps/api/migrations")
        names = ["v11_" + uuid.uuid4().hex[:12] for _ in range(2)]
        for name in names:
            conn.execute(
                text(
                    "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
                ),
                {
                    "id": uuid.uuid4(),
                    "name": name,
                    "password": hash_password("synthetic-password"),
                },
            )
    images = []
    for color in ("orange", "blue"):
        buf = io.BytesIO()
        Image.new("RGB", (32, 24), color).save(buf, "PNG")
        images.append(buf.getvalue())
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", "")
    monkeypatch.setenv(
        "VISION_V03_TEST_IMAGE_HASHES",
        ",".join(hashlib.sha256(image).hexdigest() for image in images),
    )
    monkeypatch.delenv("VISION_V03_TEST_FAIL_STAGE", raising=False)
    original = research.run_stage

    def fake_stage(name, row, prior, **kwargs):
        if name == "cv":
            assert prior["prepare"]["synthetic"] is True
            return {
                "scores": SCORES,
                "model": "synthetic-v11",
                "preprocessing": "synthetic-v11",
            }
        return original(name, row, prior, **kwargs)

    monkeypatch.setattr(research, "run_stage", fake_stage)
    original_send = httpx.Client.send

    def no_network(self, request, **kwargs):
        if request.url.host != "testserver":
            raise RuntimeError("external HTTP forbidden")
        return original_send(self, request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", no_network)
    app = create_app(Settings(url), run_check_worker=False)
    with (
        TestClient(app, headers=ORIGIN) as a,
        TestClient(
            create_app(Settings(url), run_check_worker=False), headers=ORIGIN
        ) as b,
    ):
        for client, name in ((a, names[0]), (b, names[1])):
            assert (
                client.post(
                    "/api/auth/login",
                    json={"username": name, "password": "synthetic-password"},
                ).status_code
                == 200
            )

        def create_run(client, image):
            r = client.post(
                "/api/image-inputs",
                files={"file": ("synthetic.png", image, "image/png")},
            )
            assert r.status_code == 200
            r = client.post(
                f"/api/image-inputs/{r.json()['id']}/confirm", json={"confirmed": True}
            )
            assert r.status_code == 200
            r = client.post(f"/api/image-records/{r.json()['id']}/run")
            assert r.status_code == 200
            run = r.json()["id"]
            assert (
                client.get(f"/api/research-runs/{run}").json()["status"] == "succeeded"
            )
            return run

        runs = [
            create_run(a, images[0]),
            create_run(a, images[1]),
            create_run(b, images[1]),
        ]
        yield {"a": a, "b": b, "engine": engine, "runs": runs, "app": app}
    engine.dispose()


def send(client, root, q, base="machine", key=None):
    return client.post(
        root + "/followups",
        json={"base": base, "question": q},
        headers={"Idempotency-Key": key or str(uuid.uuid4())},
    )


def test_summary_sources_drafts_versions_and_reports(ctx):
    a, b = ctx["a"], ctx["b"]
    run, other, _ = ctx["runs"]
    root = f"/api/research-runs/{run}"
    assert send(a, root, "E3 的分数及胸腔积液的概念是什么？").status_code == 202
    turn = a.get(root + "/followups").json()["items"][-1]
    assert turn["status"] == "succeeded", turn
    assert {"E3", "K3"} <= set(turn["answer"]["references"]), turn
    register = lambda client, base, **kw: client.post(
        base + "/summary-sources", json={"base": "machine", **kw}
    )
    answer = register(a, root, kind="answer", turn_id=turn["id"])
    assert answer.status_code == 200, answer.text
    answer = answer.json()["source"]
    assert answer["evidence"][0]["score"] is None
    assert (
        register(a, root, kind="answer", turn_id=turn["id"]).json()["source"] == answer
    )
    knowledge = register(a, root, kind="knowledge", turn_id=turn["id"], reference="K3")
    assert knowledge.status_code == 200, knowledge.text
    knowledge = knowledge.json()["source"]
    assert knowledge["knowledge_refs"] == answer["knowledge_refs"]
    assert register(b, root, kind="answer", turn_id=turn["id"]).status_code == 404
    assert (
        register(
            a, f"/api/research-runs/{other}", kind="answer", turn_id=turn["id"]
        ).status_code
        == 404
    )
    assert (
        register(
            a, root, kind="knowledge", turn_id=turn["id"], reference="K2"
        ).status_code
        == 404
    )
    assert send(a, root, "可以确诊吗？").status_code == 202
    invalid_turn = a.get(root + "/followups").json()["items"][-1]
    assert (
        register(a, root, kind="answer", turn_id=invalid_turn["id"]).status_code == 422
    )
    draft = a.get(root + "/draft").json()
    items = {
        f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)
    }
    body = {
        "base": draft["base"],
        "expected_revision": 0,
        "base_revision_id": None,
        "items": items,
        "note": "",
        "summary": [answer, knowledge],
    }
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    saved = a.put(root + "/draft", json=body, headers=headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["outcome"] == "applied"
    assert a.put(root + "/draft", json=body, headers=headers).json() == saved.json()
    assert a.get(root + "/draft").json()["draft"]["content"]["summary"] == [
        answer,
        knowledge,
    ]
    forged = {**answer, "text": "伪造内容"}
    invalid = {
        **body,
        "expected_revision": saved.json()["revision"],
        "summary": [forged],
    }
    assert (
        a.put(
            root + "/draft",
            json=invalid,
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).status_code
        == 422
    )
    assert b.get(root + "/draft").status_code == 404
    head = a.get(root + "/revision-head").json()
    formal = {
        "base_revision_id": None,
        "source_digest": head["source_digest"],
        "items": items,
        "note": "v1",
        "summary": [answer, knowledge],
    }
    key = str(uuid.uuid4())
    one = a.post(root + "/revisions", json=formal, headers={"Idempotency-Key": key})
    assert one.status_code == 201, one.text
    assert (
        a.post(
            root + "/revisions", json=formal, headers={"Idempotency-Key": key}
        ).json()
        == one.json()
    )
    v1 = one.json()["revision"]["id"]
    attempt = a.get(root + f"/revisions/{v1}/report/attempts").json()["items"][0]["id"]
    url = root + f"/revisions/{v1}/report/attempts/{attempt}/snapshot"
    before = a.get(url)
    assert before.status_code == 200, before.text
    assert before.json()["revision"]["content"]["summary"] == [answer, knowledge]
    second = a.post(
        root + "/revisions",
        json={**formal, "base_revision_id": v1, "note": "v2", "summary": [knowledge]},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert second.status_code == 201, second.text
    v2 = second.json()["revision"]["id"]
    assert a.get(root + f"/revisions/{v2}").json()["content"]["summary"] == [knowledge]
    assert a.get(url).json() == before.json()
    assert b.get(url).status_code == 404
    # Removing the draft selection must persist without altering the fixed v1.
    current = a.get(root + "/draft").json()["draft"]
    removed = a.put(
        root + "/draft",
        json={**body, "expected_revision": current["revision"], "summary": [knowledge]},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert removed.status_code == 200, removed.text
    assert a.get(root + "/draft").json()["draft"]["content"]["summary"] == [knowledge]
    with ctx["engine"].begin() as conn:
        conn.execute(
            text("UPDATE vision_followup_turns SET deleted=true WHERE id=:id"),
            {"id": uuid.UUID(turn["id"])},
        )
    assert register(a, root, kind="answer", turn_id=turn["id"]).status_code == 404
    assert a.get(url).json() == before.json()
    assert (
        a.post(
            root + "/revisions",
            json={**formal, "base_revision_id": v1},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).status_code
        == 409
    )


def test_direct_displayed_knowledge_is_bound_to_exact_visible_version(ctx):
    client = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    visible = client.get(root + "/knowledge/E2")
    assert visible.status_code == 200
    body = {
        "kind": "knowledge",
        "base": "machine",
        "reference": "E2",
        "knowledge_mode": "catalog",
        "display_sha256": visible.json()["display_sha256"],
    }
    result = client.post(root + "/summary-sources", json=body)
    assert result.status_code == 200, result.text
    source = result.json()["source"]
    assert (
        source["knowledge_refs"][0]["entry"]["excerpt"]["text"]
        == visible.json()["excerpt"]
    )
    assert source["references"] == ["K2"]
    assert (
        client.post(
            root + "/summary-sources", json={**body, "display_sha256": "0" * 64}
        ).status_code
        == 409
    )
    assert ctx["b"].post(root + "/summary-sources", json=body).status_code == 404
    # Local-explanation drawer resolves a different, explicitly versioned catalog.
    from medical_vision_api.knowledge_retrieval import BASE_CATALOG_SHA256

    local = client.get(
        root + "/v10-local-knowledge/E4", params={"catalog_sha256": BASE_CATALOG_SHA256}
    )
    assert local.status_code == 200, local.text
    r = client.post(
        root + "/summary-sources",
        json={
            **body,
            "reference": "E4",
            "knowledge_mode": "local",
            "display_sha256": local.json()["display_sha256"],
        },
    )
    assert r.status_code == 200, r.text
    assert (
        r.json()["source"]["knowledge_refs"][0]["entry"]["excerpt"]["text"]
        == local.json()["excerpt"]
    )


def test_concurrent_formal_save_one_version_and_conflict_is_atomic(ctx):
    client = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    assert send(client, root, "E3 的分数及胸腔积液的概念是什么？").status_code == 202
    turn = client.get(root + "/followups").json()["items"][-1]
    result = client.post(
        root + "/summary-sources",
        json={"kind": "answer", "base": "machine", "turn_id": turn["id"]},
    )
    assert result.status_code == 200, result.text
    source = result.json()["source"]
    head = client.get(root + "/revision-head").json()
    body = {
        "base_revision_id": None,
        "source_digest": head["source_digest"],
        "items": {
            f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
            for i in range(1, 6)
        },
        "note": "并发合成",
        "summary": [source],
    }
    key = str(uuid.uuid4())

    def save():
        return client.post(
            root + "/revisions", json=body, headers={"Idempotency-Key": key}
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = list(pool.map(lambda _: save(), range(2)))
    assert a.status_code == b.status_code == 201, (a.text, b.text)
    assert a.json() == b.json()
    versions = client.get(root + "/revisions").json()["items"]
    assert len(versions) == 1
    assert (
        client.post(
            root + "/revisions",
            json={**body, "note": "陈旧内容", "summary": []},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).status_code
        == 409
    )
    detail = client.get(root + "/revisions/" + versions[0]["id"]).json()
    assert detail["content"]["summary"] == [source]
    assert len(client.get(root + "/revisions").json()["items"]) == 1


def test_transaction_failure_rolls_back_revision_summary_and_check(ctx):
    client = ctx["a"]
    run = ctx["runs"][0]
    root = f"/api/research-runs/{run}"
    assert send(client, root, "E3 的分数及胸腔积液的概念是什么？").status_code == 202
    turn = client.get(root + "/followups").json()["items"][-1]
    source = client.post(
        root + "/summary-sources",
        json={"kind": "answer", "base": "machine", "turn_id": turn["id"]},
    ).json()["source"]
    head = client.get(root + "/revision-head").json()
    body = {
        "base_revision_id": None,
        "source_digest": head["source_digest"],
        "items": {
            f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
            for i in range(1, 6)
        },
        "note": "事务失败合成",
        "summary": [source],
    }
    with ctx["engine"].begin() as conn:
        conn.execute(
            text(
                "CREATE FUNCTION v13_fail_check() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic check insert failure'; END $$"
            )
        )
        conn.execute(
            text(
                "CREATE TRIGGER v13_fail_check BEFORE INSERT ON vision_revision_checks FOR EACH ROW EXECUTE FUNCTION v13_fail_check()"
            )
        )
    try:
        op = str(uuid.uuid4())
        failed = client.post(
            root + "/revisions", json=body, headers={"Idempotency-Key": op}
        )
        assert failed.status_code == 503, failed.text
        assert client.get(root + "/revisions").json()["items"] == []
        with ctx["engine"].connect() as conn:
            for table in (
                "vision_revisions",
                "vision_revision_checks",
                "vision_revision_operations",
            ):
                assert (
                    conn.execute(
                        text(f"SELECT count(*) FROM {table} WHERE run_id=:run"),
                        {"run": uuid.UUID(run)},
                    ).scalar_one()
                    == 0
                )
    finally:
        with ctx["engine"].begin() as conn:
            conn.execute(text("DROP TRIGGER v13_fail_check ON vision_revision_checks"))
            conn.execute(text("DROP FUNCTION v13_fail_check()"))
    retried = client.post(
        root + "/revisions", json=body, headers={"Idempotency-Key": op}
    )
    assert retried.status_code == 201, retried.text
    assert client.get(root + "/revisions/" + retried.json()["revision"]["id"]).json()[
        "content"
    ]["summary"] == [source]


def test_cross_account_and_run_denied_for_all_summary_operations(ctx):
    a, b = ctx["a"], ctx["b"]
    run, other, foreign = ctx["runs"]
    root = f"/api/research-runs/{run}"
    assert send(a, root, "E1 的分数及肺不张的概念是什么？").status_code == 202
    turn = a.get(root + "/followups").json()["items"][-1]
    request = {"kind": "answer", "base": "machine", "turn_id": turn["id"]}
    source = a.post(root + "/summary-sources", json=request).json()["source"]
    head = a.get(root + "/revision-head").json()
    items = {
        f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)
    }
    formal = {
        "base_revision_id": None,
        "source_digest": head["source_digest"],
        "items": items,
        "note": "合成权限测试",
        "summary": [source],
    }
    v = a.post(
        root + "/revisions", json=formal, headers={"Idempotency-Key": str(uuid.uuid4())}
    ).json()["revision"]["id"]
    attempt = a.get(root + f"/revisions/{v}/report/attempts").json()["items"][0]["id"]
    draft_base = a.get(root + "/draft").json()["base"]
    draft = {
        "base": draft_base,
        "expected_revision": 0,
        "base_revision_id": None,
        "items": items,
        "note": "x",
        "summary": [source],
    }
    endpoints = [
        root + "/followups",
        root + "/draft",
        root + "/revision-head",
        root + "/revisions",
        root + f"/revisions/{v}",
        root + f"/revisions/{v}/report/attempts",
        root + f"/revisions/{v}/report/attempts/{attempt}/snapshot",
    ]
    for url in endpoints:
        assert b.get(url).status_code == 404, url
    assert b.post(root + "/summary-sources", json=request).status_code == 404
    assert (
        b.put(
            root + "/draft", json=draft, headers={"Idempotency-Key": str(uuid.uuid4())}
        ).status_code
        == 404
    )
    assert (
        b.put(
            root + "/draft",
            json={**draft, "summary": []},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).status_code
        == 404
    )
    assert (
        b.post(
            root + "/draft/discard",
            json={"base": draft_base, "base_revision_id": None, "expected_revision": 1},
        ).status_code
        == 404
    )
    assert (
        b.post(
            root + "/revisions",
            json=formal,
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).status_code
        == 404
    )
    for run2, client in ((other, a), (foreign, b)):
        target = f"/api/research-runs/{run2}"
        other_base = client.get(target + "/draft").json()["base"]
        assert (
            client.put(
                target + "/draft",
                json={**draft, "base": other_base},
                headers={"Idempotency-Key": str(uuid.uuid4())},
            ).status_code
            == 422
        )
        other_head = client.get(target + "/revision-head").json()
        assert (
            client.post(
                target + "/revisions",
                json={**formal, "source_digest": other_head["source_digest"]},
                headers={"Idempotency-Key": str(uuid.uuid4())},
            ).status_code
            == 422
        )
        assert client.get(target + f"/revisions/{v}").status_code == 404
        assert (
            client.get(
                target + f"/revisions/{v}/report/attempts/{attempt}/snapshot"
            ).status_code
            == 404
        )


def test_changed_direct_catalog_cannot_rewrite_saved_snapshot(
    ctx, tmp_path, monkeypatch
):
    from medical_vision_api.knowledge import CATALOG

    client = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    path = tmp_path / "catalog.json"
    data = json.loads(CATALOG.read_text())
    path.write_text(json.dumps(data, ensure_ascii=False))
    monkeypatch.setenv("VISION_KNOWLEDGE_CATALOG", str(path))
    before = client.get(root + "/knowledge/E2").json()
    request = {
        "kind": "knowledge",
        "base": "machine",
        "reference": "E2",
        "knowledge_mode": "catalog",
        "display_sha256": before["display_sha256"],
    }
    source = client.post(root + "/summary-sources", json=request).json()["source"]
    head = client.get(root + "/revision-head").json()
    body = {
        "base_revision_id": None,
        "source_digest": head["source_digest"],
        "items": {
            f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
            for i in range(1, 6)
        },
        "note": "原版快照",
        "summary": [source],
    }
    saved = client.post(
        root + "/revisions", json=body, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
    assert saved.status_code == 201, saved.text
    revision = saved.json()["revision"]["id"]
    attempt = client.get(root + f"/revisions/{revision}/report/attempts").json()[
        "items"
    ][0]["id"]
    report = root + f"/revisions/{revision}/report/attempts/{attempt}/snapshot"
    fixed = client.get(report).json()
    data["E2"]["excerpt"] = "合成版本变更后的不同内容"
    path.write_text(json.dumps(data, ensure_ascii=False))
    assert (
        client.get(root + "/knowledge/E2").json()["display_sha256"]
        != before["display_sha256"]
    )
    assert client.post(root + "/summary-sources", json=request).status_code == 409
    assert client.get(report).json() == fixed
    assert (
        fixed["revision"]["content"]["summary"][0]["knowledge_refs"][0]["entry"][
            "excerpt"
        ]["text"]
        == before["excerpt"]
    )


def test_personal_record_is_owned_scoped_ordered_and_exported(ctx):
    client = ctx["a"]
    run = ctx["runs"][0]
    root = f"/api/research-runs/{run}"
    head = client.get(root + "/revision-head").json()
    items = {f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)}
    records = [
        {"id": str(uuid.uuid4()), "kind": "personal", "run_id": run, "author": "reviewer", "text": label}
        for label in ("记录一", "记录二")
    ]
    headers = lambda: {"Idempotency-Key": str(uuid.uuid4())}
    draft = {"base": head["source_digest"], "expected_revision": 0, "items": items,
             "note": "", "summary": records}
    assert client.put(root + "/draft", json=draft, headers=headers()).status_code == 200
    reloaded = client.get(root + "/draft").json()["draft"]
    assert reloaded["content"]["summary"] == records
    form = {"base_revision_id": None, "source_digest": head["source_digest"], "items": items, "note": ""}
    forged = {**records[0], "run_id": ctx["runs"][1]}
    assert client.post(root + "/revisions", json={**form, "summary": [forged]}, headers=headers()).status_code == 422
    assert ctx["b"].put(root + "/draft", json=draft, headers=headers()).status_code == 404
    records[0]["text"] = "修改记录一"
    response = client.post(root + "/revisions", json={**form, "summary": records}, headers=headers())
    assert response.status_code == 201
    receipt = response.json()
    report = f"{root}/revisions/{receipt['revision']['id']}/report/attempts/{receipt['initial_check']['attempt_id']}/snapshot"
    assert client.get(report).json()["revision"]["content"]["summary"] == records
    assert ctx["b"].get(report).status_code == 404
