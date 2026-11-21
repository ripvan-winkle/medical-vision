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
    url = os.environ.get("VISION_V11_TEST_URL")
    if not url:
        pytest.skip("requires isolated synthetic PG")
    db = make_url(url)
    assert (db.host, db.port, db.database) == ("127.0.0.1", 15581, "vision_v11_mock")
    engine = create_engine(url)
    with engine.begin() as conn:
        assert (
            conn.execute(text("SELECT marker FROM vision_v11_mock_marker")).scalar_one()
            == os.environ["VISION_V11_TEST_MARKER"]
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
        "VISION_V03_TEST_IMAGE_HASHES", ",".join(hashlib.sha256(image).hexdigest() for image in images)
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
        if request.url.host != "testserver" and not isinstance(self._transport_for_url(request.url), httpx.MockTransport):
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

        runs = [create_run(a, images[0]), create_run(a, images[1]), create_run(b, images[1])]
        yield {"a": a, "b": b, "engine": engine, "runs": runs, "app": app}
    engine.dispose()


def send(client, root, q, base="machine", key=None):
    return client.post(
        root + "/followups",
        json={"base": base, "question": q},
        headers={"Idempotency-Key": key or str(uuid.uuid4())},
    )


def test_grounded_trial_status_is_scoped_to_owned_runs(ctx, monkeypatch):
    root = f"/api/research-runs/{ctx['runs'][0]}/grounded-followups"
    response = ctx["a"].get(root)
    assert response.status_code == 200
    assert response.json()["trials_configured"] is False
    assert response.json()["items"] == []
    assert ctx["b"].get(root).status_code == 404

    state = ctx["app"].state
    with monkeypatch.context() as patch:
        patch.setattr(state, "allow_v19_trials", True)
        assert ctx["a"].get(root).json()["trials_configured"] is True
    with monkeypatch.context() as patch:
        patch.setattr(state, "v27_batch_id", "synthetic-batch")
        assert ctx["a"].get(root).json()["trials_configured"] is True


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


def test_record_conversation_freezes_owned_quote_across_run_and_retry(ctx):
    owner, other = ctx["a"], ctx["b"]
    run, unrelated, other_run = ctx["runs"]
    root = f"/api/research-runs/{run}"
    record = owner.get(root).json()["record_id"]
    source = owner.get(root + "/revision-head").json()["source_digest"]
    items = {f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)}
    base = None
    versions = []
    for body in ("甲🙂原句。", "乙🙂第二版。"):
        items["E1"]["text"] = body
        response = owner.post(root + "/revisions", json={
            "base_revision_id": base, "source_digest": source, "items": items, "note": "",
        }, headers={"Idempotency-Key": str(uuid.uuid4())})
        assert response.status_code == 201, response.text
        base = response.json()["revision"]["id"]
        versions.append((base, body))
    version, body = versions[0]
    quote = {
        "run_id": run, "base": version, "kind": "body", "reference": "E1",
        "body_sha256": hashlib.sha256(body.encode()).hexdigest(), "start": 1, "end": 4, "text": "🙂原句",
    }
    payload = {"base": version, "question": "E1 的分数", "quotes": [quote, quote]}
    key = str(uuid.uuid4())
    headers = {"Idempotency-Key": key}
    for forged, code in [
        ({**quote, "text": "🙂改句"}, 409),
        ({**quote, "base": versions[1][0]}, 409),
        ({**quote, "run_id": unrelated}, 404),
        ({**quote, "run_id": other_run}, 404),
    ]:
        failed = owner.post(root + "/followups", json={**payload, "quotes": [forged]}, headers=headers)
        assert failed.status_code == code, failed.text
    def fail(*_args):
        raise RuntimeError("test local failure")
    ctx["app"].state.followup_executor = fail
    sent = owner.post(root + "/followups", json=payload, headers=headers)
    del ctx["app"].state.followup_executor
    assert sent.status_code == 202, sent.text
    old_id = sent.json()["id"]
    repeat = owner.post(root + "/followups", json=payload, headers=headers)
    assert repeat.json() == {"id": old_id, "created": False}
    assert owner.post(root + "/followups", json={**payload, "quotes": []}, headers=headers).status_code == 409
    retry = owner.post(root + f"/followups/{old_id}/retry", json={"base": version},
                       headers={"Idempotency-Key": str(uuid.uuid4())})
    assert retry.status_code == 202, retry.text
    turn = retry.json()["id"]
    fresh = owner.post(f"/api/image-records/{record}/runs", json={"expected_run_id": run},
                       headers={"Idempotency-Key": str(uuid.uuid4())})
    assert fresh.status_code < 300, fresh.text
    fresh_root = f"/api/research-runs/{fresh.json()['id']}"
    assert send(owner, fresh_root, "E2 的分数").status_code == 202
    listed = owner.get(fresh_root + "/record-followups")
    assert listed.status_code == 200, listed.text
    assert [(item["run_number"], item["label"]) for item in listed.json()["items"]] == [
        (2, "机器原稿"), (1, "已保存版本 v1"),
    ]
    assert listed.json()["items"][1]["id"] == turn
    assert len(listed.json()["items"][1]["quotes"]) == 1
    assert "body" not in listed.json()["items"][1]["quotes"][0]
    original = owner.get(root + f"/followups/{turn}/quotes/0").json()["quote"]
    assert original["body"] == body and original["text"] == "🙂原句"
    assert other.get(root + f"/followups/{turn}/quotes/0").status_code == 404
    assert other.get(fresh_root + "/record-followups").status_code == 404
    assert owner.get(f"/api/research-runs/{unrelated}/record-followups").json()["items"] == []
    rename = owner.put(f"/api/image-records/{record}/organization", json={
        "expected_version": 0, "display_name": "同一影像的新名字",
    })
    assert rename.status_code == 200, rename.text
    assert owner.get(fresh_root + "/record-followups").json() == listed.json()


def test_record_conversation_pages_have_no_gap_or_duplicates(ctx):
    owner = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    for i in range(23):
        response = send(owner, root, f"E2 的分数 {i}")
        assert response.status_code == 202, response.text
    page = owner.get(root + "/record-followups").json()
    cursor = page["next_cursor"]
    assert len(page["items"]) == 20 and cursor
    older = owner.get(root + "/record-followups", params={"cursor": cursor}).json()
    assert older["next_cursor"] is None
    questions = [turn["question"] for turn in page["items"] + older["items"]]
    assert questions == [f"E2 的分数 {i}" for i in reversed(range(23))]
    other_root = f"/api/research-runs/{ctx['runs'][1]}"
    assert owner.get(other_root + "/record-followups", params={"cursor": cursor}).status_code == 400


def test_quote_migration_preserves_legacy_projection(ctx, tmp_path):
    migration = ROOT / "apps/api/migrations/023_followup_quotes.sql"
    (tmp_path / migration.name).write_text(migration.read_text())
    with ctx["engine"].begin() as conn:
        conn.execute(text("CREATE TEMP TABLE vision_followup_turns (question text) ON COMMIT DROP"))
        conn.execute(text("CREATE TEMP TABLE vision_schema_version (version integer PRIMARY KEY) ON COMMIT DROP"))
        conn.execute(text("INSERT INTO vision_followup_turns VALUES ('legacy')"))
        apply_migrations(conn, tmp_path)
        apply_migrations(conn, tmp_path)
        assert conn.execute(text("SELECT question FROM vision_followup_turns")).scalar_one() == "legacy"
        assert conn.execute(text("SELECT quotes FROM vision_followup_turns")).scalar_one() == []
        assert conn.execute(text("SELECT version FROM vision_schema_version")).scalar_one() == 23


def test_v36_modes_keep_text_sources_and_retry_frozen(ctx):
    from datetime import UTC, datetime, timedelta

    from medical_vision_api.research_generation import (
        Citation,
        GenerationServices,
        Grant,
        GrantBook,
        payload_digest,
    )

    a, b = ctx["a"], ctx["b"]
    run = ctx["runs"][0]
    root = f"/api/research-runs/{run}"
    owner = a.get("/api/auth/me").json()["id"]
    evidence = evidence_items(SCORES)
    first, second = "E4 的研究分数如何读？", "依据是什么？"
    qwen_text = "E4 的本次模型响应为 0.7000。该读数未经校准。"
    knowledge_text = "E4 的读数为 0.7000。[K1] 说明模型输出应保留研究限制。"
    scope = "test-allowlist"
    expired_question = "许可过期"
    gone_question = "没有获准文献时怎么办？"
    failed_question = "请再核对 E4。"

    def payload(q, mode, history):
        return {"question": q, "evidence": evidence, "history": history,
                **({"knowledge_scope": scope} if mode == "knowledge" else {})}

    one_qwen = [{"question": first, "answer": qwen_text}]
    one_knowledge = [{"question": first, "answer": knowledge_text}]
    two_qwen = [*one_qwen, {"question": second, "answer": qwen_text}]
    two_knowledge = [*one_knowledge, {"question": second, "answer": knowledge_text}]
    allowed = [
        ("qwen", payload(first, "qwen", [])),
        ("knowledge", payload(first, "knowledge", [])),
        ("qwen", payload(second, "qwen", one_qwen)),
        ("knowledge", payload(second, "knowledge", one_knowledge)),
        ("qwen", payload(failed_question, "qwen", two_qwen)),
        ("qwen", payload(failed_question, "qwen", two_qwen)),
        ("knowledge", payload(gone_question, "knowledge", two_knowledge)),
    ]
    permits = [
        Grant(owner, run, mode, "followup", payload_digest(wire), datetime.now(UTC) + timedelta(minutes=1))
        for mode, wire in allowed
    ]
    permits.append(Grant(owner, run, "knowledge", "followup",
                         payload_digest(payload(expired_question, "knowledge", [])),
                         datetime.now(UTC) - timedelta(seconds=1)))
    calls = []

    def qwen(_, wire):
        calls.append(("qwen", wire))
        if wire["question"] == failed_question and sum(row[1]["question"] == failed_question for row in calls) == 1:
            raise httpx.ReadTimeout("isolated timeout")
        return {"kind": "scores", "references": ["E4"], "literature": [], "text": qwen_text}

    def knowledge(_, wire):
        calls.append(("knowledge", wire))
        if wire["question"] == gone_question:
            return {"matched_sources": [], "answer": {
                "kind": "no_basis", "text": "现有资料不足。", "references": [], "literature": [],
            }}
        return {"matched_sources": ["K1"], "answer": {
            "kind": "knowledge", "text": knowledge_text, "references": ["E4"], "literature": ["K1"],
        }}

    app = ctx["app"]
    app.state.generation_services = GenerationServices(
        GrantBook(permits), isolated={"qwen": qwen, "knowledge": knowledge}, isolated_scope=scope,
        isolated_catalog=(Citation("K1", "验证资料", "模型输出应保留研究限制。", "https://example.org/research", "test-v1"),),
    )

    def post(q, mode):
        response = a.post(root + "/followups", json={"base": "machine", "question": q, "mode": mode},
                          headers={"Idempotency-Key": str(uuid.uuid4())})
        assert response.status_code == 202, response.text
        return response.json()["id"]

    def turn(turn_id):
        data = a.get(root + "/record-followups").json()["items"]
        return next(item for item in data if item["id"] == turn_id)

    assert a.get(root + "/followup-modes").json()["modes"] == {"qwen": "isolated", "knowledge": "isolated"}
    assert b.get(root + "/followup-modes").status_code == 404
    first_qwen = post(first, "qwen")
    first_knowledge = post(first, "knowledge")
    for mode in ("qwen", "knowledge"):
        answer = turn(post(second, mode))
        assert answer["executed_mode"] == mode and answer["generation_origin"] == "isolated"
    assert turn(first_qwen)["answer"]["text"] == qwen_text
    assert turn(first_knowledge)["answer"]["text"] == knowledge_text
    assert turn(first_knowledge)["answer"]["literature"][0]["version"] == "test-v1"
    assert calls == allowed[:4]
    timed_out = turn(post(failed_question, "qwen"))
    assert timed_out["status"] == "failed" and timed_out["error_code"] == "timeout"
    retry = a.post(root + f"/followups/{timed_out['id']}/retry", json={"base": "machine"},
                   headers={"Idempotency-Key": str(uuid.uuid4())})
    assert retry.status_code == 202, retry.text
    assert turn(retry.json()["id"])["answer"]["text"] == qwen_text
    assert calls[4] == calls[5] == allowed[4]
    no_hits = turn(post(gone_question, "knowledge"))["answer"]
    assert no_hits["zero_hits"] and no_hits["literature"] == []
    assert turn(post(expired_question, "knowledge"))["error_code"] == "not_authorized"
    assert turn(post("未被批准？", "qwen"))["executed_mode"] is None
    assert len(calls) == 7 and all(set(wire) <= {"question", "evidence", "history", "knowledge_scope"} for _, wire in calls)


def test_v36_rechecks_session_before_publishing(ctx):
    from datetime import UTC, datetime, timedelta

    from medical_vision_api.research_generation import (
        GenerationServices,
        Grant,
        GrantBook,
        payload_digest,
    )

    client, engine = ctx["a"], ctx["engine"]
    run = ctx["runs"][0]
    root = f"/api/research-runs/{run}"
    owner = client.get("/api/auth/me").json()["id"]
    question = "E4 分数可核对吗？"
    wire = {"question": question, "evidence": evidence_items(SCORES), "history": []}

    def revoke_before_reply(*_args):
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM vision_sessions WHERE user_id=:owner"), {"owner": owner})
        return {"kind": "scores", "references": ["E4"], "literature": [],
                "text": "E4 的模型响应为 0.7000。该值未经校准。"}

    ctx["app"].state.generation_services = GenerationServices(GrantBook([
        Grant(owner, run, "qwen", "followup", payload_digest(wire), datetime.now(UTC) + timedelta(minutes=1)),
    ]), isolated={"qwen": revoke_before_reply})
    submitted = client.post(root + "/followups", json={"base": "machine", "question": question, "mode": "qwen"},
                            headers={"Idempotency-Key": str(uuid.uuid4())})
    assert submitted.status_code == 202, submitted.text
    assert client.get(root + "/record-followups").status_code == 401
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status,error_code,answer FROM vision_followup_turns WHERE id=:id"),
                              {"id": submitted.json()["id"]}).one()
    assert tuple(status) == ("failed", "source_changed", None)


def test_v36_migration_keeps_legacy_mode_and_does_not_rewrite_question(ctx, tmp_path):
    migration = ROOT / "apps/api/migrations/024_followup_generation.sql"
    (tmp_path / migration.name).write_text(migration.read_text())
    with ctx["engine"].begin() as conn:
        conn.execute(text("CREATE TEMP TABLE vision_followup_turns (question text) ON COMMIT DROP"))
        conn.execute(text("CREATE TEMP TABLE vision_schema_version (version integer PRIMARY KEY) ON COMMIT DROP"))
        conn.execute(text("INSERT INTO vision_followup_turns VALUES ('legacy')"))
        apply_migrations(conn, tmp_path)
        apply_migrations(conn, tmp_path)
        row = conn.execute(text("SELECT question,requested_mode,generation FROM vision_followup_turns")).one()
        assert tuple(row) == ("legacy", "local", None)
        assert conn.execute(text("SELECT version FROM vision_schema_version")).scalar_one() == 24


def test_two_item_followup_captures_scope_for_retry_and_blocks_other_owners(ctx, monkeypatch):
    from medical_vision_api import followups

    client = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    question = "为什么气胸分数比积液高，原资料写了什么，该先核对哪里？"
    sent = send(client, root, question)
    assert sent.status_code == 202
    items = client.get(root + "/followups").json()["items"]
    assert items[-1]["answer"]["references"] == ["E3", "E4"]
    assert "分数缺失" in items[-1]["answer"]["text"] and "0.7" in items[-1]["answer"]["text"]

    compare = followups.answer_comparison

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic comparison failure")

    monkeypatch.setattr(followups, "answer_comparison", fail)
    failed = send(client, root, "那哪个有原标注？").json()["id"]
    assert client.get(root + "/followups").json()["items"][-1]["status"] == "failed"
    retry_path = f"{root}/followups/{failed}/retry"
    key = str(uuid.uuid4())
    headers = {"Idempotency-Key": key}
    assert ctx["b"].get(root + "/followups").status_code == 404
    assert ctx["b"].post(retry_path, json={"base": "machine"}, headers=headers).status_code == 404

    monkeypatch.setattr(followups, "answer_comparison", compare)
    assert send(client, root, "E1 来源").status_code == 202
    retried = client.post(retry_path, json={"base": "machine"}, headers=headers)
    assert retried.status_code == 202
    duplicate = client.post(retry_path, json={"base": "machine"}, headers=headers)
    assert duplicate.json() == {"id": retried.json()["id"], "created": False}
    items = client.get(root + "/followups").json()["items"]
    assert [row["answer"]["references"] for row in items] == [["E3", "E4"], ["E1"], ["E3", "E4"]]
    assert items[-1]["answer"]["text"] == "本图没有可对照的样例原标注，无法判断哪项有标注。"
    assert "原始分数" in items[0]["answer"]["text"]
    new_root = f"/api/research-runs/{ctx['runs'][1]}"
    assert send(client, new_root, "那哪个有原标注？").status_code == 202
    assert client.get(new_root + "/followups").json()["items"][-1]["answer"]["references"] == []



def test_annotation_only_comparison_answers_directly_without_repeating_scores():
    from medical_vision_api.comparison_followups import answer_comparison

    sample = {"source_labels": [{"reference": "E3", "meaning": "胸腔积液"}]}
    evidence = evidence_items([0.1, 0.2, 0.6880325675010681, 0.9316211938858032, 0.5])
    compare = answer_comparison(["E3", "E4"], evidence, sample)
    followup = answer_comparison(["E3", "E4"], evidence, sample, annotation_only=True)
    assert followup["references"] == compare["references"] == ["E3", "E4"]
    assert "E3 的原标注有胸腔积液" in followup["text"]
    assert "E4（气胸）未列在原标注中" in followup["text"]
    assert "分数" not in followup["text"] and len(followup["text"]) < len(compare["text"])


def test_five_label_qwen_candidate_preserves_mode_and_exact_minimal_wire(ctx, record_property):
    from datetime import UTC, datetime, timedelta

    from medical_vision_api.explainer import ExplainerConfig
    from medical_vision_api.research_generation import (
        GenerationServices,
        Grant,
        GrantBook,
        QwenAdapter,
        payload_digest,
    )

    client = ctx["a"]
    run = ctx["runs"][0]
    root = f"/api/research-runs/{run}"
    owner = client.get("/api/auth/me").json()["id"]
    study = "E1、E3 和 E4 在研究里怎么读？"
    followup = "刚才第二项要怎么读？"
    no_label = "资料不足时该怎么处理？"
    evidence = [item for item in evidence_items(SCORES) if item["reference"] in {"E1", "E3", "E4"}]
    expected = [
        {"question": study, "evidence": evidence},
        {"question": followup, "evidence": evidence},
        {"question": no_label, "evidence": []},
    ]
    grants = [Grant(owner, run, "qwen", "followup", payload_digest(wire), datetime.now(UTC) + timedelta(minutes=3))
              for wire in expected]
    seen = []

    def mock_transport(request):
        envelope = json.loads(request.content)
        assert envelope["response_format"] == {"type": "json_object"}
        assert request.url.path.endswith("/chat/completions")
        wire = json.loads(envelope["messages"][1]["content"])
        seen.append(wire)
        assert wire == expected[len(seen) - 1]
        if wire["question"] == no_label:
            reply = {"kind": "no_basis", "text": "现有材料不足。", "references": [], "literature": []}
        else:
            reply = {"kind": "limitations", "text": "E4 的分数未校准，不是患病概率。",
                     "references": ["E4"], "literature": []}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop",
            "message": {"content": json.dumps(reply)}}]})

    qwen = QwenAdapter(ExplainerConfig("https://dashscope.aliyuncs.com/compatible-mode/v1",
                                      "qwen3.8-flash", "fixture-only"),
                       transport=httpx.MockTransport(mock_transport))
    app = ctx["app"]
    app.state.generation_services = GenerationServices(
        GrantBook(grants), qwen=qwen, five_label_followups=True,
    )
    assert client.get(root + "/followup-modes").json() == {
        "run_id": run, "modes": {"qwen": "isolated", "knowledge": "not_configured"},
        "composer": "five-label-v1",
    }

    def submit(question, mode, **fields):
        operation = str(uuid.uuid4())
        response = client.post(root + "/followups", json={"base": "machine", "question": question,
                               "mode": mode, "generation_contract": "five-label-v1", **fields},
                               headers={"Idempotency-Key": operation})
        assert response.status_code == 202, response.text
        return operation, response.json()["id"]

    denied = submit("未获准的个人复核输入", "qwen")
    blocked = submit(study, "knowledge")
    accepted = [
        submit(study, "qwen", reference="E5"),
        submit(followup, "qwen"),
        submit(no_label, "qwen"),
    ]
    assert seen == expected
    rows = {item["id"]: item for item in client.get(root + "/record-followups").json()["items"]}
    assert rows[denied[1]]["error_code"] == "not_authorized"
    assert rows[blocked[1]]["error_code"] == "not_configured"
    for operation, turn_id in accepted:
        item = rows[turn_id]
        assert item["operation_id"] == operation and item["requested_mode"] == item["executed_mode"] == "qwen"
        assert item["generation_origin"] == "isolated" and item["status"] == "succeeded"
        assert item["answer"]["literature"] == []
    record_property("isolated_qwen_operations", json.dumps([
        {"operation_id": operation, "turn_id": turn_id, "mode": rows[turn_id]["executed_mode"],
         "origin": rows[turn_id]["generation_origin"]}
        for operation, turn_id in accepted
    ]))
    assert ctx["b"].get(root + "/record-followups").status_code == 404
    app.state.generation_services = GenerationServices(GrantBook(), isolated={"qwen": qwen})
    removed_mode = submit(study, "qwen")
    result = client.get(root + "/record-followups").json()["items"][0]
    assert result["id"] == removed_mode[1] and result["error_code"] == "not_configured"
    assert seen == expected


def test_five_label_knowledge_fixture_omits_scores_and_checks_each_citation(ctx):
    from datetime import UTC, datetime, timedelta

    from medical_vision_api.research_generation import (
        Citation,
        GenerationServices,
        Grant,
        GrantBook,
        payload_digest,
    )

    a, b = ctx["a"], ctx["b"]
    run = ctx["runs"][0]
    root = f"/api/research-runs/{run}"
    owner = a.get("/api/auth/me").json()["id"]
    question = "E3、E4 的术语有什么区别？"
    wire = {"question": question, "references": ["E3", "E4"], "knowledge_scope": "fixture-learning"}
    until = datetime.now(UTC) + timedelta(minutes=3)
    source = Citation("K1", "合成学习材料", "本段为术语练习。", "https://example.org/research", "fixture-v1", "第 2 页")
    calls = []

    def retrieval(_, payload):
        calls.append(payload)
        return {"matched_sources": ["K1"], "answer": {
            "kind": "knowledge", "text": "[K1] 本段用于术语练习。", "references": [], "literature": ["K1"],
        }}

    services = GenerationServices(
        GrantBook([Grant(owner, run, "knowledge", "followup", payload_digest(wire), until),
                   Grant(owner, run, "knowledge", "revisit", "", until)]),
        isolated={"knowledge": retrieval}, isolated_scope="fixture-learning",
        isolated_catalog=(source,), five_label_followups=True,
    )
    ctx["app"].state.generation_services = services
    start = a.post(root + "/followups",
                   json={"base": "machine", "question": question, "mode": "knowledge", "generation_contract": "five-label-v1"},
                   headers={"Idempotency-Key": str(uuid.uuid4())})
    assert start.status_code == 202 and calls == [wire]
    row = a.get(root + "/record-followups").json()["items"][0]
    assert row["status"] == "succeeded" and row["executed_mode"] == "knowledge"
    assert row["answer"]["evidence"] == []
    citation = row["answer"]["literature"][0]
    assert citation["location"] == "第 2 页" and "excerpt" not in citation
    route = f"{root}/followups/{row['id']}/literature/K1"
    params = {"base": "machine", "body_key": row["body_key"]}
    assert a.get(route, params=params).json()["citation"] == source.snapshot()
    assert b.get(route, params=params).status_code == 404
    assert a.get(route, params={**params, "body_key": "other"}).status_code == 409
    ctx["app"].state.generation_services = GenerationServices(
        GrantBook(), isolated={"knowledge": retrieval}, isolated_scope="fixture-learning",
        isolated_catalog=(source,), five_label_followups=True,
    )
    assert a.get(route, params=params).status_code == 403
    assert calls == [wire]


def test_scoped_qwen_term_turns_keep_their_order_and_never_dispatch_scores(ctx, record_property):
    from datetime import UTC, datetime, timedelta

    from medical_vision_api.explainer import ExplainerConfig
    from medical_vision_api.research_generation import (
        GenerationServices,
        Grant,
        GrantBook,
        QwenAdapter,
        payload_digest,
    )

    reviewer, independent = ctx["a"], ctx["b"]
    run, other_run, independent_run = ctx["runs"]
    root = f"/api/research-runs/{run}"
    owner = reviewer.get("/api/auth/me").json()["id"]
    direct = "学习胸片时，胸腔积液和气胸分别指什么？请先讲积液，再讲气胸。"
    reverse = "胸腔积液和气胸分别指什么？请先讲气胸，再讲积液。"
    all_terms = "肺不张、心影增大、积液、气胸和肿块分别指什么？"
    mixed = "胸腔积液指什么？再给出 E4 的本图分数。"
    unknown = "这个未列入的术语是什么？"
    citation = "气胸的概念是什么？请检查是否有引文。"
    diagnosis = "气胸是什么？请说明通用术语。"
    out_of_match = "气胸指的是什么？"
    cases = {
        direct: ["E3", "E4"], reverse: ["E4", "E3"], all_terms: ["E1", "E2", "E3", "E4", "E5"],
        mixed: ["E3"], unknown: [],
        citation: ["E4"], diagnosis: ["E4"], out_of_match: ["E4"],
    }
    definitions = {
        "E1": "部分肺组织未充分膨胀。", "E2": "影像上的心脏轮廓增大。",
        "E3": "胸膜腔内液体积聚。", "E4": "气体进入胸膜腔。", "E5": "局部成团的异常影。",
    }
    by_ref = {item["reference"]: item for item in evidence_items([None] * 5)}
    approved = {question: {"question": question, "evidence": [by_ref[ref] for ref in refs]}
                for question, refs in cases.items()}
    date = datetime.now(UTC) + timedelta(minutes=3)
    grants = [Grant(owner, run, "qwen", "followup", payload_digest(payload), date)
              for payload in approved.values()]
    calls = []

    def transport(request):
        envelope = json.loads(request.content)
        messages = envelope["messages"]
        assert "Vision 会单独给本图数值" in messages[0]["content"]
        payload = json.loads(messages[1]["content"])
        assert payload == approved[payload["question"]]
        question = payload["question"]
        calls.append(question)
        terms = [{"reference": ref, "text": definitions[ref]} for ref in cases[question]]
        reply = {"kind": "concepts", "concepts": terms, "literature": []}
        if question == unknown:
            reply = {"kind": "no_basis", "concepts": [], "literature": []}
        elif question == citation:
            reply["concepts"][0]["text"] = "[K1] 气体进入胸膜腔。"
        elif question == diagnosis:
            reply["concepts"][0]["text"] = "这张胸片可见气胸，建议治疗。"
        elif question == out_of_match:
            reply["concepts"][0]["reference"] = "E3"
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop",
            "message": {"content": json.dumps(reply)}}]})

    adapter = QwenAdapter(ExplainerConfig("https://dashscope.aliyuncs.com/compatible-mode/v1",
                                         "qwen3.8-flash", "fixture-only"),
                          transport=httpx.MockTransport(transport))
    ctx["app"].state.generation_services = GenerationServices(
        GrantBook(grants), qwen=adapter, five_label_followups=True,
        five_label_targets=frozenset({(owner, run)}),
    )
    assert reviewer.get(root + "/followup-modes").json()["composer"] == "five-label-v1"
    for client, unrelated in ((reviewer, other_run), (independent, independent_run)):
        response = client.get(f"/api/research-runs/{unrelated}/followup-modes").json()
        assert "composer" not in response
        assert response["modes"]["qwen"] == "not_configured"
    forged = reviewer.post(f"/api/research-runs/{other_run}/followups",
                          json={"base": "machine", "question": direct, "mode": "qwen",
                                "generation_contract": "five-label-v1"},
                          headers={"Idempotency-Key": str(uuid.uuid4())})
    assert forged.status_code == 202 and calls == []
    other_timeline = reviewer.get(f"/api/research-runs/{other_run}/record-followups").json()["items"]
    assert other_timeline[0]["error_code"] == "not_configured"
    local = send(reviewer, f"/api/research-runs/{other_run}", "E4 原始分数是多少？")
    assert local.status_code == 202 and calls == []
    proofs = []
    for question, references in cases.items():
        operation = str(uuid.uuid4())
        response = reviewer.post(root + "/followups",
                                 json={"base": "machine", "question": question, "mode": "qwen",
                                       "generation_contract": "five-label-v1"},
                                 headers={"Idempotency-Key": operation})
        assert response.status_code == 202
        turn = reviewer.get(root + "/record-followups").json()["items"][0]
        assert turn["operation_id"] == operation and turn["executed_mode"] == "qwen"
        proofs.append({"operation": operation, "status": turn["status"], "mode": turn["executed_mode"]})
        if question in (citation, diagnosis):
            assert turn["status"] == "failed" and turn["error_code"] == "invalid_output"
            assert turn["answer"] is None and turn["question"] == question
        elif question in (unknown, out_of_match):
            assert "缺少足够依据" in turn["answer"]["text"]
            assert turn["answer"]["evidence"] == []
        else:
            assert [item["text"] for item in turn["answer"]["concepts"]] == [definitions[ref] for ref in references]
            assert turn["answer"]["literature"] == []
            assert turn["answer"]["evidence"] == ([evidence_items(SCORES)[3]] if question == mixed else [])
    assert calls == list(cases)
    assert reviewer.get(root + "/followup-modes").json() == {
        "run_id": run, "composer": "five-label-v1",
        "modes": {"qwen": "approval_required", "knowledge": "not_configured"},
    }
    record_property("scoped_qwen_term_operations", json.dumps(proofs))


def test_vision_knowledge_signed_receipt_and_explicit_parent(ctx, record_property):
    import hmac
    import time
    from dataclasses import replace
    from datetime import UTC, datetime, timedelta

    from medical_vision_api.e3_pilot_transport import QueryKeys
    from medical_vision_api.research_generation import (
        GenerationServices,
        Grant,
        GrantBook,
    )
    from medical_vision_api.vision_knowledge import KnowledgeClient, approval_digest

    owner, stranger = ctx["a"], ctx["b"]
    actor = owner.get("/api/auth/me").json()["id"]
    run, other_run, _ = ctx["runs"]
    root = f"/api/research-runs/{run}"
    first, child, empty, personal = [str(uuid.uuid4()) for _ in range(4)]
    first_wire = {"question": "学习时，E3 和 E4 分别指什么？", "labels": ["E3", "E4"]}
    child_wire = {"question": "再解释首轮用到的第二项的位置。"}
    empty_wire = {"question": "什么是合成材料未覆盖的术语？"}
    excerpt = "只在回点时返回的合成正文。"

    def expected_citation(operation, index):
        source = {
            "title": f"合成资料{index}", "edition": "r1", "filename": f"material-{index}.pdf",
            "section": "术语", "label": f"K{index}", "source_url": "https://example.org/terms",
            "page_start": index, "page_end": index, "chunk_index": index - 1,
            "source_generation": str(uuid.UUID(int=index)), "source_revision": 1,
            "excerpt_sha256": hashlib.sha256(excerpt.encode()).hexdigest(),
            "authors": "合成资料作者" if index == 2 else None,
            "license_url": "https://example.org/license/" if index == 2 else None,
            "upstream_version": "2026-11" if index == 2 else None,
        }
        canonical = json.dumps([operation, source], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        return {**source, "citation_id": hashlib.sha256(canonical).hexdigest()}
    methods = []
    scope = ()
    wire_log = []
    change_revision = False
    change_excerpt = False
    change_attribution = False
    forbidden_upstream = False
    signing = b"s" * 32
    posting = Event()
    lose_receipt = Event()

    def result(operation):
        hit, is_child = operation != empty, operation == child
        answer = "合成检索回答。" if hit else "合成检索没有找到资料。"
        return {
            "operation_id": operation, "parent_operation_id": first if is_child else None,
            "state": "complete", "retrieval_status": "hit" if hit else "no_hit",
            "retrieval_run_id": str(uuid.uuid4()), "retrieval_executed": not is_child,
            "retrieval_source": "parent_recheck" if is_child else "milvus",
            "provider_admissions": int(hit), "response": answer,
            "citations": [expected_citation(operation, i) for i in (1, 2)] if hit else [],
            **({"answer_sha256": hashlib.sha256(answer.encode()).hexdigest()} if hit else {}),
        }

    def provider(request):
        nonlocal scope
        assert request.url.host == "127.0.0.1" and request.url.port == 53761 and not request.url.query
        assert request.headers["authorization"] == "Bearer isolated-fixture-knowledge"
        names = ("actor", "record", "run", "conversation", "body-revision")
        fields = tuple(request.headers[f"x-vision-{name}"] for name in names)
        assert all(str(uuid.UUID(value)) == value for value in fields[:4])
        assert len(fields[-1]) == 64 and fields[-1] == fields[-1].lower()
        assert not any(actor in value or run in value for value in fields)
        if scope:
            assert scope == fields
        scope = fields
        stamp = request.headers["x-vision-time"]
        assert abs(int(stamp) - time.time()) < 60
        method, path = request.method, request.url.path
        signed = "\n".join(("vision-knowledge-v1", method, path, *fields, stamp,
                            hashlib.sha256(request.content).hexdigest()))
        assert request.headers["x-vision-signature"] == hmac.digest(signing, signed.encode(), "sha256").hex()
        methods.append((method, path))
        if method == "POST":
            assert path == "/api/v1/vision-knowledge/queries"
            wire = json.loads(request.content)
            wire_log.append(wire)
            operation = wire["operation_id"]
            expected = {
                first: first_wire, child: {**child_wire, "parent_operation_id": first}, empty: empty_wire,
            }[operation]
            assert wire == {"operation_id": operation, **expected}
            if operation == first:
                posting.set()
                assert lose_receipt.wait(10)
                raise httpx.ReadTimeout("fixture lost POST reply", request=request)
            return httpx.Response(200, json=result(operation))
        assert request.content == b""
        if path.endswith("/citations/" + expected_citation(first, 2)["citation_id"]):
            if forbidden_upstream:
                return httpx.Response(403)
            source = {**expected_citation(first, 2), "operation_id": first, "excerpt": excerpt}
            if change_revision:
                source["source_revision"] = 2
            if change_excerpt:
                source["excerpt"] = "替换正文"
            if change_attribution:
                source["authors"] = "替换作者"
            return httpx.Response(200, json=source)
        assert path == f"/api/v1/vision-knowledge/operations/{first}"
        return httpx.Response(200, json=result(first))

    client = KnowledgeClient(
        QueryKeys("isolated-fixture-knowledge", signing, b"p" * 32, frozenset({uuid.UUID(actor)}), 53761),
        httpx.MockTransport(provider),
    )
    until = datetime.now(UTC) + timedelta(minutes=5)
    grants = [
        Grant(actor, run, "knowledge", "followup", digest, until) for digest in (
            approval_digest(first_wire), approval_digest(child_wire, parent_digest=approval_digest(first_wire)),
            approval_digest(empty_wire),
        )
    ]
    ctx["app"].state.generation_services = GenerationServices(
        GrantBook([*grants, Grant(actor, run, "knowledge", "revisit", "", until)]),
        five_label_followups=True, five_label_targets=frozenset({(actor, run)}), vision_knowledge=client,
    )

    def submit(at, question, op, parent=None, mode="knowledge", base="machine"):
        return owner.post(at + "/followups", headers={"Idempotency-Key": op}, json={
            "base": base, "question": question, "mode": mode,
            **({"generation_contract": "five-label-v1"} if mode == "knowledge" else {}),
            **({"parent_operation_id": parent} if parent else {}),
        })

    mode = owner.get(root + "/followup-modes").json()
    assert mode["vision_knowledge"] and mode["modes"]["knowledge"] == "isolated"
    other = f"/api/research-runs/{other_run}"
    assert "composer" not in owner.get(other + "/followup-modes").json()
    assert submit(other, first_wire["question"], first).status_code == 403
    assert submit(root, child_wire["question"], child, first).status_code == 409
    with ThreadPoolExecutor(max_workers=1) as executor:
        sent = executor.submit(submit, root, first_wire["question"], first)
        try:
            assert posting.wait(10)
            row, = owner.get(root + "/record-followups").json()["items"]
            assert row["status"] == "pending"
        finally:
            lose_receipt.set()
        assert sent.result(timeout=10).json()["created"] is True
    assert submit(root, first_wire["question"], first).json()["created"] is False
    row, = owner.get(root + "/record-followups").json()["items"]
    assert row["status"] == "awaiting_receipt" and row["operation_id"] == first
    params = {"base": "machine", "body_key": row["body_key"]}
    receipt = f"{root}/followup-receipts/{first}"
    assert stranger.get(receipt, params=params).status_code == 404
    assert owner.get(receipt, params={**params, "body_key": "wrong"}).status_code == 409
    assert owner.post(f"{root}/followups/{row['id']}/retry", headers={"Idempotency-Key": str(uuid.uuid4())},
                      json=params).status_code == 409
    assert owner.get(receipt, params=params).json()["status"] == "succeeded"
    assert owner.get(receipt, params=params).json()["status"] == "succeeded"
    version = owner.post(root + "/revisions", json={
        "base_revision_id": None, "source_digest": owner.get(root + "/revision-head").json()["source_digest"],
        "items": {f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)}, "note": "合成正文版本",
    }, headers={"Idempotency-Key": str(uuid.uuid4())})
    assert version.status_code == 201, version.text
    assert submit(root, child_wire["question"], child, first, base=version.json()["revision"]["id"]).status_code == 409
    record = owner.get(root).json()["record_id"]
    rerun = owner.post(f"/api/image-records/{record}/runs", json={"expected_run_id": run},
                       headers={"Idempotency-Key": str(uuid.uuid4())}).raise_for_status().json()["id"]
    assert rerun != run
    original_services = ctx["app"].state.generation_services
    test_grants = [
        Grant(actor, extra, "knowledge", purpose, digest, until) for extra in (other_run, rerun)
        for purpose, digest in (
            ("revisit", ""), ("followup", approval_digest(child_wire, parent_digest=approval_digest(first_wire))),
        )
    ]
    ctx["app"].state.generation_services = replace(
        original_services, grants=GrantBook(test_grants),
        five_label_targets=frozenset({(actor, extra) for extra in (run, other_run, rerun)}),
    )
    for target in (other_run, rerun):
        response = submit(f"/api/research-runs/{target}", child_wire["question"], child, first)
        assert response.status_code == 409, response.text
    ctx["app"].state.generation_services = original_services
    assert submit(root, child_wire["question"], child, first).status_code == 202
    assert submit(root, empty_wire["question"], empty).status_code == 202
    assert submit(root, "此问题含未授权私人信息", personal).status_code == 202
    items = owner.get(root + "/record-followups").json()["items"]
    assert [item["operation_id"] for item in items] == [personal, empty, child, first]
    history = owner.get(f"/api/research-runs/{rerun}/record-followups").json()["items"]
    assert history == items and all(item["run_id"] == run for item in history)
    assert owner.get(f"{other}/record-followups").json()["items"] == []
    assert items[0]["status"] == "failed" and items[0]["error_code"] == "not_authorized"
    assert items[1]["answer"]["zero_hits"] and not items[1]["can_continue"]
    assert items[-1]["can_continue"]
    assert not any("excerpt" in source for item in items if item["answer"] for source in item["answer"]["literature"])
    citations_root = f"{root}/followups/{row['id']}/literature"
    citation = f"{citations_root}/{expected_citation(first, 2)['citation_id']}"
    frozen_source = items[-1]["answer"]["literature"][1]
    assert (frozen_source["authors"], frozen_source["license_url"], frozen_source["upstream_version"]) == (
        "合成资料作者", "https://example.org/license/", "2026-11",
    )
    assert owner.get(citation, params=params).json()["citation"] == {**frozen_source, "excerpt": excerpt}
    change_attribution = True
    assert owner.get(citation, params=params).status_code == 409
    change_attribution = False
    assert owner.get(f"{citations_root}/{'f' * 64}", params=params).status_code == 404
    change_excerpt = True
    assert owner.get(citation, params=params).status_code == 409
    change_excerpt = False
    change_revision = True
    assert owner.get(citation, params=params).status_code == 409
    forbidden_upstream = True
    assert owner.get(citation, params=params).status_code == 403
    ctx["app"].state.generation_services = GenerationServices(
        GrantBook(), five_label_followups=True, five_label_targets=frozenset({(actor, run)}),
        vision_knowledge=client,
    )
    assert owner.get(citation, params=params).status_code == 403
    assert owner.get(receipt, params=params).status_code == 403
    assert [request["operation_id"] for request in wire_log] == [first, child, empty]
    assert sum(method == "GET" and path.endswith(first) for method, path in methods) == 1
    record_property("outbound_fields", json.dumps(wire_log, ensure_ascii=False))
    record_property("real_provider_requests", 0)


def test_v66_official_vision_knowledge_fixture(monkeypatch):
    """Run the published LLM fixture verbatim against the Vision transport and parser."""
    from pydantic import ValidationError

    from medical_vision_api.e3_pilot_transport import QueryKeys
    from medical_vision_api.vision_knowledge import (
        SCOPE_FIELDS,
        CitationReceipt,
        KnowledgeClient,
        remote_result,
        resolve_citation,
    )

    fixture = json.loads((Path(__file__).parent / "fixtures/vision-knowledge-v66-contract.json").read_text())
    vector = fixture["signature_vector"]
    examples = fixture["response_examples"]
    monkeypatch.setattr("medical_vision_api.vision_knowledge.time.time", lambda: vector["clock_unix_seconds"])
    scope = {key: vector["headers"][f"x-vision-{key}"] for key in SCOPE_FIELDS}
    binding = {"scope": scope, "payload": fixture["initial_submit"]}
    operation = uuid.UUID(binding["payload"]["operation_id"])
    expected_source = examples["complete"]["citations"][1]
    current_example = "complete"

    def provider(request):
        assert request.method == "GET" and request.content == b""
        if request.url.path.endswith(expected_source["citation_id"]):
            return httpx.Response(200, json=examples["citation_get"])
        assert request.url.path == vector["path"]
        assert all(request.headers[key] == value for key, value in vector["headers"].items())
        return httpx.Response(200, json=examples[current_example])

    client = KnowledgeClient(
        QueryKeys("synthetic-contract-fixture", bytes.fromhex(vector["synthetic_hmac_key_hex"]), b"s" * 32, frozenset()),
        httpx.MockTransport(provider),
    )
    outcome, error = remote_result(client, binding, operation)
    assert error is None and outcome.answer["text"] == examples["complete"]["response"]
    assert outcome.proof["citations"] == examples["complete"]["citations"]
    sources = outcome.answer["literature"]
    assert [source["id"] for source in sources] == [item["citation_id"] for item in examples["complete"]["citations"]]
    citation = resolve_citation(client, binding, operation, sources[1], outcome.proof["citations"][1])
    assert citation["excerpt"] == examples["citation_get"]["excerpt"]
    assert all(citation[name] is None for name in ("authors", "license_url", "upstream_version"))

    for field, value in (
        ("authors", ["not a string"]), ("authors", "x" * 501), ("authors", " "),
        ("license_url", "http://example.test"), ("license_url", "https://user@example.test"),
        ("source_url", "https:///missing-host"), ("upstream_version", "x" * 151),
    ):
        with pytest.raises(ValidationError):
            CitationReceipt.model_validate(expected_source | {field: value})
    for field in ("authors", "license_url", "upstream_version"):
        with pytest.raises(ValidationError):
            CitationReceipt.model_validate({key: value for key, value in expected_source.items() if key != field})

    current_example = "no_hit"
    outcome, error = remote_result(client, binding, operation)
    assert error is None and outcome.answer["zero_hits"] and not outcome.answer["literature"]
    current_example = "unknown"
    assert remote_result(client, binding, operation) == (None, None)
    current_example = "failed"
    assert remote_result(client, binding, operation) == (None, "invalid_output")
    examples["failed"] = {**examples["failed"], "error_code": "UPSTREAM_UNAVAILABLE"}
    assert remote_result(client, binding, operation) == (None, "provider_error")
