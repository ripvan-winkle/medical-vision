"""Offline follow-ups: dedicated disposable PG and synthetic images only."""

import hashlib
import io
import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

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
    url = os.environ.get("VISION_V12_TEST_URL")
    if not url:
        pytest.skip("requires isolated synthetic PG")
    db = make_url(url)
    assert (db.host, db.port, db.database) == ("127.0.0.1", 15591, "vision_v12_mock")
    engine = create_engine(url)
    with engine.begin() as conn:
        assert (
            conn.execute(text("SELECT marker FROM vision_v12_mock_marker")).scalar_one()
            == os.environ["VISION_V12_TEST_MARKER"]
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


def test_three_turns_idempotence_scope_and_forbidden_questions(ctx):
    a, b = ctx["a"], ctx["b"]
    run, other, _ = ctx["runs"]
    root = f"/api/research-runs/{run}"
    key = str(uuid.uuid4())
    assert a.get(root + "/followups").json()["items"] == []
    one = send(a, root, "E1 来源是什么", key=key)
    assert one.status_code == 202
    assert send(a, root, "E1 来源是什么", key=key).json() == {
        "id": one.json()["id"],
        "created": False,
    }
    assert send(a, root, "E2 来源是什么", key=key).status_code == 409
    assert send(a, root, "这个分数意味着什么").status_code == 202
    assert send(a, root, "侧别是什么").status_code == 202
    rows = a.get(root + "/followups").json()["items"]
    assert (
        len(rows) == 3
        and rows[1]["answer"]["focus"] == "E1"
        and "0.1249" in rows[1]["answer"]["text"]
    )
    assert "侧别" in rows[2]["answer"]["text"]
    assert send(a, root, "E1 可以确诊吗").status_code == 202
    assert "超出" in a.get(root + "/followups").json()["items"][-1]["answer"]["text"]
    assert a.get(f"/api/research-runs/{other}/followups").json()["items"] == []
    assert b.get(root + "/followups").status_code == 404
    assert send(b, root, "E1 来源").status_code == 404
    assert (
        b.post(
            root + f"/followups/{one.json()['id']}/retry",
            json={"base": "machine"},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).status_code
        == 404
    )
    assert b.delete(root + f"/followups/{one.json()['id']}").status_code == 404
    assert (
        send(a, root, "  ").status_code == 422
        and send(a, root, "x" * 501).status_code == 422
    )


def test_revision_conversations_are_isolated(ctx):
    a = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    head = a.get(root + "/revision-head").json()
    body = {
        "base_revision_id": None,
        "source_digest": head["source_digest"],
        "items": {
            f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
            for i in range(1, 6)
        },
        "note": "版本一",
    }
    r = a.post(
        root + "/revisions", json=body, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
    assert r.status_code == 201, r.text
    rev1 = r.json()["revision"]["id"]
    assert send(a, root, "E2 的分数", base=rev1).status_code == 202
    assert len(a.get(root + "/followups", params={"base": rev1}).json()["items"]) == 1
    assert a.get(root + "/followups").json()["items"] == []
    body.update({"base_revision_id": rev1, "note": "版本二"})
    r = a.post(
        root + "/revisions", json=body, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
    assert r.status_code == 201, r.text
    rev2 = r.json()["revision"]["id"]
    assert a.get(root + "/followups", params={"base": rev2}).json()["items"] == []
    assert len(a.get(root + "/followups", params={"base": rev1}).json()["items"]) == 1
    assert ctx["b"].get(root + "/followups", params={"base": rev1}).status_code == 404


def test_failure_retry_delete_and_no_failed_context(ctx):
    a = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"

    def fail(*args):
        raise RuntimeError("synthetic failure")

    ctx["app"].state.followup_executor = fail
    failed = send(a, root, "E2 为什么").json()["id"]
    assert a.get(root + "/followups").json()["items"][0]["status"] == "failed"
    ctx["app"].state.followup_executor = answer_question
    assert send(a, root, "这个分数意味着什么").status_code == 202
    rows = a.get(root + "/followups").json()["items"]
    assert rows[1]["answer"]["focus"] is None
    key = str(uuid.uuid4())
    retry = a.post(
        root + f"/followups/{failed}/retry",
        json={"base": "machine"},
        headers={"Idempotency-Key": key},
    )
    assert retry.status_code == 202
    assert a.post(
        root + f"/followups/{failed}/retry",
        json={"base": "machine"},
        headers={"Idempotency-Key": key},
    ).json() == {"id": retry.json()["id"], "created": False}
    rows = a.get(root + "/followups").json()["items"]
    assert len(rows) == 2 and rows[-1]["answer"]["focus"] == "E2"
    ctx["app"].state.followup_executor = fail
    another = send(a, root, "E4 什么").json()["id"]
    assert a.delete(root + f"/followups/{another}").status_code == 200
    assert len(a.get(root + "/followups").json()["items"]) == 2


def test_concurrent_duplicate_and_session_revocation(ctx):
    a = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    started, release = Event(), Event()

    def slow(*args):
        started.set()
        assert release.wait(5)
        return answer_question(*args)

    ctx["app"].state.followup_executor = slow
    key = str(uuid.uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(send, a, root, "E1 的来源", "machine", key)
        assert started.wait(5)
        duplicate = send(a, root, "E1 的来源", key=key)
        assert duplicate.status_code == 202 and duplicate.json()["created"] is False
        assert a.post("/api/auth/logout").status_code == 200
        release.set()
        assert first.result(timeout=5).status_code == 202
    with ctx["engine"].connect() as conn:
        row = conn.execute(
            text(
                "SELECT status,error_code FROM vision_followup_turns WHERE operation_id=:op"
            ),
            {"op": uuid.UUID(key)},
        ).one()
    assert row == ("failed", "identity_changed")


def test_abandoned_pending_recovers_failed_without_regeneration(ctx):
    a = ctx["a"]
    run = ctx["runs"][0]
    root = f"/api/research-runs/{run}"
    body_key = a.get(root + "/followups").json()["body_key"]
    with ctx["engine"].begin() as conn:
        owner = conn.execute(
            text("SELECT owner_id FROM vision_research_runs WHERE id=:run"),
            {"run": uuid.UUID(run)},
        ).scalar_one()
        turn = uuid.uuid4()
        conn.execute(
            text(
                "INSERT INTO vision_followup_turns(id,owner_id,run_id,body_key,operation_id,question,fingerprint,status,created_at) VALUES(:id,:owner,:run,:key,:op,'E1 来源','synthetic','pending',now()-interval '31 seconds')"
            ),
            {
                "id": turn,
                "owner": owner,
                "run": uuid.UUID(run),
                "key": body_key,
                "op": uuid.uuid4(),
            },
        )
    first = a.get(root + "/followups").json()["items"]
    assert (
        len(first) == 1
        and first[0]["status"] == "failed"
        and first[0]["error_code"] == "interrupted"
    )
    assert a.get(root + "/followups").json()["items"] == first
    result = a.post(
        root + f"/followups/{turn}/retry",
        json={"base": "machine"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert (
        result.status_code == 202
        and a.get(root + "/followups").json()["items"][0]["status"] == "succeeded"
    )


def test_five_knowledge_questions_and_frozen_snapshot(ctx, monkeypatch):
    from medical_vision_api import followup_knowledge
    from medical_vision_api.knowledge_retrieval import retrieve_by_label

    a, b = ctx["a"], ctx["b"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    questions = [
        "肺不张是什么意思？",
        "心影增大的知识说明是什么？",
        "胸腔积液是什么意思？",
        "气胸是什么意思？",
        "肿块是什么意思？",
    ]
    for number, question in enumerate(questions, 1):
        assert send(a, root, question).status_code == 202
        turn = a.get(root + "/followups").json()["items"][-1]
        assert turn["answer"]["references"] == [f"K{number}"]
        source = a.get(root + f"/followups/{turn['id']}/knowledge/K{number}")
        assert (
            source.status_code == 200
            and source.json()["snapshot"]["entry"]["excerpt"]["text"]
        )
        if number == 2:
            assert (
                source.json()["snapshot"]["entry"]["excerpt"]["text"]
                == "CTR measurement is influenced by several factors – such as respiratory phase and radiographic projection – which contribute to variability in its application."
            )
            assert "不能单独定义" in turn["answer"]["text"]
        if number == 4:
            assert (
                source.json()["snapshot"]["entry"]["excerpt"]["text"]
                == "An abnormal collection of air in the space between the thin layer of tissue that covers the lungs and the chest cavity."
            )
        assert (
            b.get(root + f"/followups/{turn['id']}/knowledge/K{number}").status_code
            == 404
        )
    item = a.get(root + "/followups").json()["items"][1]
    path = root + f"/followups/{item['id']}/knowledge/K2"
    frozen = a.get(path).json()
    monkeypatch.setattr(
        followup_knowledge, "retrieve_by_label", lambda label: {"status": "read_failed"}
    )
    assert a.get(path).json() == frozen
    ctx["app"].state.followup_snapshot_reader = lambda _: (_ for _ in ()).throw(
        OSError("synthetic failure")
    )
    assert a.get(path).status_code == 503
    del ctx["app"].state.followup_snapshot_reader
    assert a.get(path).json() == frozen
    assert retrieve_by_label("心影增大")["status"] == "matched"


def test_mixed_missing_knowledge_and_boundaries(ctx, monkeypatch):
    from medical_vision_api import followup_knowledge

    a = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    for question, refs in [
        ("E1 的分数及肺不张的概念是什么？", ["E1", "K1"]),
        ("E3 的分数及胸腔积液的概念是什么？", ["E3", "K3"]),
    ]:
        assert send(a, root, question).status_code == 202
        answer = a.get(root + "/followups").json()["items"][-1]["answer"]
        assert answer["references"] == refs
        if refs[0] == "E3":
            assert "缺失" in answer["text"]
    monkeypatch.setattr(
        followup_knowledge,
        "retrieve_by_label",
        lambda _: {"status": "no_match", "entries": []},
    )
    assert send(a, root, "E1 的分数及肺不张的概念是什么？").status_code == 202
    answer = a.get(root + "/followups").json()["items"][-1]["answer"]
    assert answer["references"] == ["E1"] and "没有" in answer["text"]
    for question in (
        "气胸能判断本图左侧吗？",
        "E1 可以确诊吗？",
        "肿块如何治疗？",
        "糖尿病是什么意思？",
    ):
        assert send(a, root, question).status_code == 202
        value = a.get(root + "/followups").json()["items"][-1]["answer"]
        assert not any(x.startswith("K") for x in value["references"])


def test_v11_frozen_answer_structure_remains_readable(ctx):
    a = ctx["a"]
    run = ctx["runs"][0]
    root = f"/api/research-runs/{run}"
    key = a.get(root + "/followups").json()["body_key"]
    old = {"text": "旧版合成回答", "references": ["E1"], "focus": "E1"}
    with ctx["engine"].begin() as conn:
        owner = conn.execute(
            text("SELECT owner_id FROM vision_research_runs WHERE id=:run"),
            {"run": uuid.UUID(run)},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO vision_followup_turns(id,owner_id,run_id,body_key,operation_id,question,fingerprint,status,answer,focus) VALUES(:id,:owner,:run,:key,:op,'旧版问题','legacy','succeeded',CAST(:answer AS jsonb),'E1')"
            ),
            {
                "id": uuid.uuid4(),
                "owner": owner,
                "run": uuid.UUID(run),
                "key": key,
                "op": uuid.uuid4(),
                "answer": json.dumps(old, ensure_ascii=False),
            },
        )
    result = a.get(root + "/followups").json()["items"]
    assert result[0]["answer"] == old
    assert send(a, root, "这个分数意味着什么？").status_code == 202
    assert a.get(root + "/followups").json()["items"][-1]["answer"]["focus"] == "E1"


def test_knowledge_focus_continues_to_evidence_and_back(ctx):
    a = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    for question in ("肺不张是什么意思？", "这项的分数呢？", "这个概念呢？"):
        assert send(a, root, question).status_code == 202
    rows = a.get(root + "/followups").json()["items"]
    assert (
        rows[0]["answer"]["references"] == ["K1"] and rows[0]["answer"]["focus"] == "E1"
    )
    assert (
        rows[1]["answer"]["references"] == ["E1"]
        and "0.1249" in rows[1]["answer"]["text"]
    )
    assert rows[2]["answer"]["references"] == ["K1"]


@pytest.mark.parametrize(
    "status,expected",
    [
        ("no_match", "没有"),
        ("content_missing", "内容缺失"),
        ("read_failed", "读取失败"),
    ],
)
def test_three_knowledge_failure_states_preserve_evidence(
    ctx, monkeypatch, status, expected
):
    from medical_vision_api import followup_knowledge

    monkeypatch.setattr(
        followup_knowledge,
        "retrieve_followup_knowledge",
        lambda _: {"status": status, "entries": []},
    )
    a = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    assert send(a, root, "E3 的分数及胸腔积液的概念是什么？").status_code == 202
    answer = a.get(root + "/followups").json()["items"][-1]["answer"]
    assert (
        answer["references"] == ["E3"]
        and "缺失" in answer["text"]
        and expected in answer["text"]
    )


def test_missing_passage_distinguished_from_unreadable_catalog(tmp_path, monkeypatch):
    from medical_vision_api import followup_knowledge

    monkeypatch.setattr(
        followup_knowledge,
        "retrieve_by_label",
        lambda _: {"status": "read_failed", "entries": []},
    )
    catalog = tmp_path / "catalog.json"
    catalog.write_text(
        json.dumps({"E1": {"label": "肺不张", "concept": ""}}, ensure_ascii=False)
    )
    monkeypatch.setattr(followup_knowledge, "CATALOG", catalog)
    assert (
        followup_knowledge.retrieve_followup_knowledge("肺不张")["status"]
        == "content_missing"
    )
    catalog.unlink()
    assert (
        followup_knowledge.retrieve_followup_knowledge("肺不张")["status"]
        == "read_failed"
    )


def test_five_evidence_questions_and_report_snapshot_unchanged(ctx):
    a = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    head = a.get(root + "/revision-head").json()
    body = {
        "base_revision_id": None,
        "source_digest": head["source_digest"],
        "items": {
            f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
            for i in range(1, 6)
        },
        "note": "合成保存快照",
    }
    saved = a.post(
        root + "/revisions", json=body, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
    assert saved.status_code == 201
    revision = saved.json()["revision"]["id"]
    attempt = a.get(root + f"/revisions/{revision}/report/attempts").json()["items"][0][
        "id"
    ]
    report = root + f"/revisions/{revision}/report/attempts/{attempt}/snapshot"
    before = a.get(report).json()
    for i in range(1, 6):
        assert (
            send(a, root, f"E{i} 的来源和分数是什么？", base=revision).status_code
            == 202
        )
        answer = a.get(root + "/followups", params={"base": revision}).json()["items"][
            -1
        ]["answer"]
        assert answer["references"] == [f"E{i}"]
        assert ("缺失" if i == 3 else f"{SCORES[i - 1]:.4f}") in answer["text"]
    assert a.get(report).json() == before
