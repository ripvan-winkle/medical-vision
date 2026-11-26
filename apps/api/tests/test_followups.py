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
from anyio.lowlevel import checkpoint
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
NO_EFFUSION_SIDE = "这张片的现有资料没有标明积液在左侧还是右侧，当前无法判断。"


def test_qwen_stream_delivers_completed_segments_before_provider_finishes():
    from time import monotonic

    from medical_vision_api.research_generation import stream_teaching_reply

    parts = [
        {"kind": "education", "text": "肺不张指肺组织没有充分扩张。", "references": ["K1"]},
        {"kind": "education", "text": "这是一般教学术语。", "references": ["K1"]},
    ]
    observed = []

    def frame(content, reason=None):
        return "data: " + json.dumps({"choices": [{"delta": {"content": content}, "finish_reason": reason}]})

    class LiveResponse:
        def iter_lines(self):
            first = json.dumps(parts[0], ensure_ascii=False)
            yield frame('{"segments":[' + first[:10])
            assert observed == []
            yield frame(first[10:] + ",")
            assert observed == [[parts[0]]]
            yield frame(json.dumps(parts[1], ensure_ascii=False) + "]}")
            assert observed == [[parts[0]], parts]
            yield frame(None, "stop")
            yield "data: [DONE]"

    answer = stream_teaching_reply(LiveResponse(), monotonic() + 3, lambda segments: observed.append(segments[:]))
    assert answer["text"] == "\n\n".join(part["text"] for part in parts)
    assert answer["references"] == ["K1"]


def test_followup_stream_releases_bounded_read_slots():
    from contextlib import ExitStack

    from medical_vision_api.followup_stream import read_slot

    operation, other = uuid.uuid4(), uuid.uuid4()
    with read_slot(operation, "session-a") as reader_a, read_slot(operation, "session-a") as reader_b:
        assert reader_a and reader_b
        with read_slot(operation, "session-b") as same_operation, read_slot(other, "session-a") as same_session:
            assert not same_operation and not same_session
    with read_slot(operation, "session-a") as replacement:
        assert replacement
    with ExitStack() as readers:
        for number in range(12):
            assert readers.enter_context(read_slot(uuid.uuid4(), str(number)))
        with read_slot(uuid.uuid4(), "independent") as excess:
            assert not excess


def test_disconnected_stream_keeps_its_slot_until_blocking_read_returns(monkeypatch):
    from types import SimpleNamespace

    import anyio
    from fastapi import HTTPException, Request

    from medical_vision_api import followups
    from medical_vision_api.followup_stream import read_slot
    from medical_vision_api.identity import COOKIE, digest

    entered, release = Event(), Event()
    cancellation = []
    operation = uuid.uuid4()

    def delayed_identity(request):
        entered.set()
        assert release.wait(5)
        raise HTTPException(401, "fixture session ended")

    monkeypatch.setattr(followups, "current", delayed_identity)

    async def receive():
        return {"type": "http.request"}

    async def read():
        request = Request({"type": "http", "app": SimpleNamespace(state=SimpleNamespace(followup_streaming=True)),
                           "headers": [(b"cookie", f"{COOKIE}=reader".encode())]}, receive=receive)
        stream = await followups.followup_events(uuid.uuid4(), operation, request, "machine", "machine:test")
        iterator = stream.body_iterator
        try:
            with anyio.CancelScope() as cancel:
                cancellation.append(cancel)
                await anext(iterator)
        finally:
            await iterator.aclose()

    async def observe():
        async with anyio.create_task_group() as group:
            group.start_soon(read)
            try:
                assert await anyio.to_thread.run_sync(entered.wait, 3)
                cancellation[0].cancel()
                await checkpoint()
                with read_slot(operation, digest("reader")) as second:
                    assert second
                    with read_slot(operation, digest("reader")) as excess:
                        assert not excess
            finally:
                release.set()
        with read_slot(operation, digest("reader")) as first, read_slot(operation, digest("reader")) as second:
            assert first and second

    anyio.run(observe)


def test_stream_events_reopen_on_the_same_owned_operation(ctx):
    import asyncio

    from fastapi import Request

    from medical_vision_api.followup_stream import write_preview
    from medical_vision_api.followups import followup_events
    from medical_vision_api.identity import COOKIE
    from medical_vision_api.research_generation import GenerationServices, GrantBook

    run = uuid.UUID(ctx["runs"][0])
    operation = uuid.uuid4()
    client = ctx["a"]
    root = f"/api/research-runs/{run}"
    response = client.post(root + "/followups", headers={"Idempotency-Key": str(operation)},
                           json={"base": "machine", "question": "E1 的分数是什么？"})
    response.raise_for_status()
    turn = response.json()["id"]
    body = client.get(root + "/followups").json()["body_key"]
    app = ctx["app"]
    app.state.followup_streaming = True
    app.state.generation_services = GenerationServices(GrantBook(), five_label_followups=True)

    def viewer(browser):
        return Request({"type": "http", "app": app, "headers": [
            (b"cookie", f"{COOKIE}={browser.cookies.get(COOKIE)}".encode())
        ]}, receive=lambda: received())

    async def received():
        return {"type": "http.request"}

    async def exercise():
        with ctx["engine"].begin() as conn:
            conn.execute(text("UPDATE vision_followup_turns SET status='pending', answer=NULL WHERE id=:id"), {"id": turn})
            write_preview(conn, turn, "第一段")
        first = await followup_events(run, operation, viewer(client), "machine", body)
        first_stream = first.body_iterator
        assert json.loads((await anext(first_stream)).removeprefix("data: "))["preview"] == "第一段"
        await first_stream.aclose()
        with ctx["engine"].begin() as conn:
            write_preview(conn, turn, "第一段\n\n第二段")
        second = await followup_events(run, operation, viewer(client), "machine", body)
        replay = json.loads((await anext(second.body_iterator)).removeprefix("data: "))
        assert replay == {"operation_id": str(operation), "status": "pending", "preview": "第一段\n\n第二段"}
        await second.body_iterator.aclose()
        forbidden = await followup_events(run, operation, viewer(ctx["b"]), "machine", body)
        denied = json.loads((await anext(forbidden.body_iterator)).removeprefix("data: "))
        assert denied["status"] == "unavailable" and denied["preview"] == ""
        await forbidden.body_iterator.aclose()
        with ctx["engine"].begin() as conn:
            count = conn.execute(text("SELECT count(*) FROM vision_followup_turns WHERE operation_id=:op"),
                                 {"op": operation}).scalar_one()
            assert count == 1

    asyncio.run(exercise())


def test_rag_progress_accepts_only_bound_ordered_signed_get():
    from fastapi import HTTPException

    from medical_vision_api.e3_pilot_transport import QueryKeys
    from medical_vision_api.vision_knowledge import KnowledgeClient, progress_preview

    actor = uuid.uuid4()
    operation = uuid.uuid4()
    refs = ["a" * 64]
    receipt = {
        "operation_id": str(operation), "parent_operation_id": None, "state": "pending",
        "segments": [{"seq": 1, "text": "授权片段", "citation_refs": refs}],
    }
    status = 200
    requests = []
    supports_wait = True

    def provider(request):
        requests.append((request.method, request.url.path))
        assert request.url.path in (
            f"/api/v1/vision-knowledge/operations/{operation}/progress",
            f"/api/v1/vision-knowledge/operations/{operation}/progress/wait/1",
        )
        assert request.headers["X-Vision-Signature"] and not request.content
        if "/wait/" in request.url.path and not supports_wait:
            return httpx.Response(404)
        return httpx.Response(status, json=receipt)

    client = KnowledgeClient(
        QueryKeys("test-only", b"s" * 32, b"t" * 32, frozenset({actor}), 53761),
        httpx.MockTransport(provider),
    )
    binding = {"scope": client.scope(actor, "record", "run", "body"), "payload": {}}
    assert progress_preview(client, binding, operation) == ("pending", "授权片段", 1, False)
    assert progress_preview(client, binding, operation, after_seq=1) == ("pending", "授权片段", 1, True)
    supports_wait = False
    assert progress_preview(client, binding, operation, after_seq=1) == ("pending", "授权片段", 1, False)
    receipt["segments"][0]["seq"] = 2
    assert progress_preview(client, binding, operation) is None
    status = 403
    with pytest.raises(HTTPException, match="知识权限"):
        progress_preview(client, binding, operation)
    assert [method for method, _ in requests] == ["GET"] * 6


def test_qwen_worker_stream_survives_reader_disconnect(ctx, monkeypatch):
    import asyncio

    from fastapi import Request

    from medical_vision_api import followups
    from medical_vision_api.explainer import ExplainerConfig
    from medical_vision_api.identity import COOKIE
    from medical_vision_api.invited_learning import InvitedAccess
    from medical_vision_api.research_generation import GenerationServices, QwenAdapter

    first = "肺不张指肺的部分组织未完全扩张。"
    second = "发生肺不张时，受影响部分的充气量会减少。"
    first_ready, second_ready = Event(), Event()
    release_second, finish = Event(), Event()
    calls = []

    def sse(value, reason=None):
        data = {"choices": [{"delta": {"content": value}, "finish_reason": reason}]}
        return ("data: " + json.dumps(data, ensure_ascii=False) + "\n\n").encode()

    def part(value):
        return json.dumps({"kind": "education", "text": value, "references": ["K1"]}, ensure_ascii=False)

    class LiveBody(httpx.SyncByteStream):
        def __iter__(self):
            yield sse('{"segments":[' + part(first) + ",")
            first_ready.set()
            assert release_second.wait(5)
            yield sse(part(second) + "]}")
            second_ready.set()
            assert finish.wait(5)
            yield sse(None, "stop")
            yield b"data: [DONE]\n\n"

    def provider(request):
        calls.append(json.loads(request.content))
        return httpx.Response(200, stream=LiveBody())

    run, client, app = uuid.UUID(ctx["runs"][0]), ctx["a"], ctx["app"]
    root = f"/api/research-runs/{run}"
    body = client.get(root + "/followups").json()["body_key"]
    operation = uuid.uuid4()
    monkeypatch.setattr(followups, "sample_for_body", lambda scope: {"sample_id": "fixture"})
    app.state.followup_streaming = True
    app.state.generation_services = GenerationServices(
        InvitedAccess(None), five_label_followups=True, private_learning_only=True,
        qwen=QwenAdapter(ExplainerConfig("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-fixture", "fixture"),
                         transport=httpx.MockTransport(provider)),
    )
    request_body = {"base": "machine", "body_key": body, "question": "E1 的肺不张是什么意思？",
                    "mode": "qwen", "generation_contract": "five-label-v1"}
    headers = {"Idempotency-Key": str(operation)}

    async def listen():
        async def receive():
            return {"type": "http.request"}
        request = Request({"type": "http", "app": app, "headers": [
            (b"cookie", f"{COOKIE}={client.cookies.get(COOKIE)}".encode())
        ]}, receive=receive)
        response = await followups.followup_events(run, operation, request, "machine", body)
        iterator = response.body_iterator
        snapshot = json.loads((await anext(iterator)).removeprefix("data: "))
        await iterator.aclose()
        return snapshot

    with ThreadPoolExecutor(max_workers=1) as worker:
        posted = worker.submit(client.post, root + "/followups", headers=headers, json=request_body)
        try:
            assert first_ready.wait(8), posted.result().text if posted.done() else "provider did not start"
            assert asyncio.run(listen()) == {"operation_id": str(operation), "status": "pending", "preview": first}
            release_second.set()
            assert second_ready.wait(5)
            assert asyncio.run(listen()) == {"operation_id": str(operation), "status": "pending",
                                            "preview": first + "\n\n" + second}
        finally:
            release_second.set()
            finish.set()
        assert posted.result().status_code == 202
    final = client.get(root + "/followups").json()["items"][0]
    assert final["status"] == "succeeded" and final["answer"]["text"] == first + "\n\n" + second
    assert final["answer"]["references"] == ["K1"]
    assert len(calls) == 1 and calls[0]["stream"] is True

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
def ctx(tmp_path, monkeypatch, request):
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
        for name, role in zip(names, getattr(request, "param", ("user", "user")), strict=True):
            conn.execute(
                text(
                    "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,:role,:password)"
                ),
                {
                    "id": uuid.uuid4(),
                    "name": name,
                    "role": role,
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


def test_v52_current_image_laterality_without_config_and_legacy_readback(ctx, monkeypatch):
    client = ctx["a"]
    root = f"/api/research-runs/{ctx['runs'][0]}"
    original_question = "这张片的积液在哪一侧？"
    old_answer = {
        "text": "积液（E3）：模型分数为 0.6880。该分数未经校准。", "references": ["E3"], "focus": "E3",
    }
    old_operation = str(uuid.uuid4())
    with monkeypatch.context() as legacy:
        legacy.setattr(ctx["app"].state, "followup_executor", lambda *_: old_answer, raising=False)
        old_id = send(client, root, original_question, key=old_operation).raise_for_status().json()["id"]
    for mode, question, reference in (
        ("local", original_question, None),
        ("qwen", "这张片的积液在哪侧？", None),
        ("knowledge", "这张片的积液在左边还是右边？", None),
        ("knowledge", "这张片积液在右侧吗", None),
        ("qwen", "哪边？", "E3"),
        ("knowledge", "在哪一侧？", "E3"),
    ):
        result = client.post(root + "/followups", headers={"Idempotency-Key": str(uuid.uuid4())},
                             json={"base": "machine", "question": question, "mode": mode, "reference": reference})
        assert result.status_code == 202, result.text
        history = client.get(root + "/record-followups").raise_for_status().json()["items"]
        turn = next(item for item in history if item["id"] == result.json()["id"])
        assert turn["status"] == "succeeded" and NO_EFFUSION_SIDE in turn["answer"]["text"]
        assert "分数" not in turn["answer"]["text"]
        assert turn["answer"]["references"] == ["E3"]
        assert not turn.get("executed_mode") and not turn.get("generation_origin") and not turn.get("requested_mode")
        assert next(item for item in history if item["id"] == old_id)["answer"] == old_answer
    assert send(client, root, original_question, key=old_operation).json() == {"id": old_id, "created": False}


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


@pytest.mark.parametrize("receipt_case", ["existing", "missing", "late"])
@pytest.mark.parametrize("base_url", [None, "https://vision-knowledge.internal.test:8443"],
                         ids=["loopback", "production-https"])
def test_vision_knowledge_signed_receipt_and_independent_queries(ctx, record_property, receipt_case, base_url):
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

    receipt_missing = receipt_case != "existing"

    owner, stranger = ctx["a"], ctx["b"]
    actor = owner.get("/api/auth/me").json()["id"]
    run, other_run, _ = ctx["runs"]
    root = f"/api/research-runs/{run}"
    first, child, empty, personal = [str(uuid.uuid4()) for _ in range(4)]
    first_wire = {"question": "学习时，E3 和 E4 分别指什么？", "labels": ["E3", "E4"]}
    child_wire = {"question": "气胸的典型征象是什么？", "labels": ["E4"]}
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
    lookup = "missing" if receipt_missing else "complete"
    signing = b"s" * 32
    posting = Event()
    lose_receipt = Event()

    def result(operation):
        hit = operation != empty
        answer = "合成检索回答。" if hit else "合成检索没有找到资料。"
        return {
            "operation_id": operation, "parent_operation_id": None,
            "state": "complete", "retrieval_status": "hit" if hit else "no_hit",
            "retrieval_run_id": str(uuid.uuid4()), "retrieval_executed": True,
            "retrieval_source": "milvus",
            "provider_admissions": int(hit), "response": answer,
            "citations": [expected_citation(operation, i) for i in (1, 2)] if hit else [],
            **({"answer_sha256": hashlib.sha256(answer.encode()).hexdigest()} if hit else {}),
        }

    def provider(request):
        nonlocal scope
        origin = base_url or "http://127.0.0.1:53761"
        assert str(request.url) == origin + request.url.path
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
                first: first_wire, child: child_wire, empty: empty_wire,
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
        if lookup == "missing":
            return httpx.Response(404, json={"detail": {"code": "OPERATION_NOT_FOUND"}})
        if lookup == "wrong-code":
            return httpx.Response(404, json={"detail": {"code": "CITATION_NOT_FOUND"}})
        if lookup == "proxy":
            return httpx.Response(404, text="<html>not found</html>", headers={"content-type": "text/html"})
        if lookup == "empty":
            return httpx.Response(404)
        if lookup == "timeout":
            raise httpx.ReadTimeout("fixture GET timeout", request=request)
        if lookup == "unauthorized":
            return httpx.Response(403, json={"detail": {"code": "OPERATION_NOT_FOUND"}})
        if lookup == "unknown":
            return httpx.Response(202, json={
                **result(first), "state": "unknown", "retrieval_status": "pending",
                "response": None, "citations": [], "provider_admissions": 0,
            })
        if lookup == "failed":
            return httpx.Response(200, json={
                **result(first), "state": "failed", "retrieval_status": "pending",
                "response": None, "citations": [], "provider_admissions": 0, "error_code": "STOPPED",
            })
        return httpx.Response(200, json=result(first))

    client = KnowledgeClient(
        QueryKeys("isolated-fixture-knowledge", signing, b"p" * 32, frozenset({uuid.UUID(actor)}), 53761),
        httpx.MockTransport(provider), base_url=base_url,
    )
    until = datetime.now(UTC) + timedelta(minutes=5)
    grants = [
        Grant(actor, run, "knowledge", "followup", digest, until) for digest in (
            approval_digest(first_wire), approval_digest(child_wire),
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

    ctx["app"].state.knowledge_followup_required = True
    mode = owner.get(root + "/followup-modes").json()
    assert mode["knowledge_required"] and mode["vision_knowledge"] and mode["modes"]["knowledge"] == "isolated"
    for alternate in ("local", "qwen"):
        assert submit(root, first_wire["question"], str(uuid.uuid4()), mode=alternate).status_code == 422
    ctx["app"].state.knowledge_submission_enabled = False
    paused = owner.get(root + "/followup-modes").json()
    assert paused["modes"] == {**mode["modes"], "knowledge": "not_configured"}
    assert submit(root, first_wire["question"], first).status_code == 503
    assert owner.get(root + "/record-followups").json()["items"] == []
    assert not methods
    ctx["app"].state.knowledge_submission_enabled = True
    other = f"/api/research-runs/{other_run}"
    assert "composer" not in owner.get(other + "/followup-modes").json()
    assert submit(other, first_wire["question"], first).status_code == 403
    assert submit(root, child_wire["question"], child, first).status_code == 422
    with ThreadPoolExecutor(max_workers=1) as executor:
        sent = executor.submit(submit, root, first_wire["question"], first)
        try:
            assert posting.wait(10)
            row, = owner.get(root + "/record-followups").json()["items"]
            assert row["status"] == "pending"
            if receipt_missing:
                in_flight = owner.get(f"{root}/followup-receipts/{first}",
                                      params={"base": "machine", "body_key": row["body_key"]})
                assert in_flight.status_code == 200 and in_flight.json()["status"] == "pending"
                with ctx["engine"].begin() as conn:
                    conn.execute(text("""
                        UPDATE vision_followup_turns SET created_at=now()-interval '31 seconds'
                        WHERE operation_id=:op
                    """), {"op": first})
                aged = owner.get(f"{root}/followup-receipts/{first}",
                                 params={"base": "machine", "body_key": row["body_key"]})
                assert aged.status_code == 200 and aged.json()["status"] == "awaiting_receipt"
                assert submit(root, empty_wire["question"], empty).status_code == 409
        finally:
            lose_receipt.set()
        assert sent.result(timeout=10).json()["created"] is True
    ctx["app"].state.knowledge_submission_enabled = False
    assert submit(root, first_wire["question"], first).json()["created"] is False
    ctx["app"].state.knowledge_submission_enabled = True
    row, = owner.get(root + "/record-followups").json()["items"]
    assert row["status"] == "awaiting_receipt" and row["operation_id"] == first
    params = {"base": "machine", "body_key": row["body_key"]}
    receipt = f"{root}/followup-receipts/{first}"
    assert stranger.get(receipt, params=params).status_code == 404
    assert owner.get(receipt, params={**params, "body_key": "wrong"}).status_code == 409
    assert owner.post(f"{root}/followups/{row['id']}/retry", headers={"Idempotency-Key": str(uuid.uuid4())},
                      json=params).status_code == 409
    if receipt_missing:
        count = len(methods)
        other_body = owner.get(other + "/followups", params={"base": "machine"}).json()["body_key"]
        assert owner.get(f"{other}/followup-receipts/{first}",
                         params={"base": "machine", "body_key": other_body}).status_code == 404
        assert len(methods) == count
        for lookup in ("proxy", "empty", "wrong-code", "timeout", "unauthorized"):
            checked = owner.get(receipt, params=params)
            if lookup == "unauthorized":
                assert checked.status_code == 403
            else:
                assert checked.status_code == 200 and checked.json()["status"] == "awaiting_receipt"
        lookup = "missing"
        checked = owner.get(receipt, params=params)
        assert checked.status_code == 200 and checked.json()["status"] == "awaiting_receipt"
        assert checked.json()["turn"]["receipt_recheck_at"]
        assert owner.get(receipt, params=params).json() == checked.json()
        if receipt_case == "late":
            lookup = "unknown"
            pending = owner.get(receipt, params=params).json()["turn"]
            assert pending["status"] == "awaiting_receipt" and "receipt_recheck_at" not in pending
            lookup = "missing"
            assert owner.get(receipt, params=params).json()["turn"] == pending
            lookup = "found"
            recovered = owner.get(receipt, params=params).json()["turn"]
            assert recovered["status"] == "succeeded" and recovered["operation_id"] == first
            assert [request["operation_id"] for request in wire_log] == [first]
            return
        with ctx["engine"].begin() as conn:
            conn.execute(text("""
                UPDATE vision_followup_turns
                SET generation=jsonb_set(generation, '{vision_knowledge,receipt_recheck_at}',
                    to_jsonb((now() - interval '1 second')::text))
                WHERE operation_id=:op
            """), {"op": first})
        checked = owner.get(receipt, params=params)
        assert checked.status_code == 200 and checked.json()["status"] == "awaiting_receipt"
        assert checked.json()["turn"]["receipt_unconfirmed"] is True
        assert "receipt_recheck_at" not in checked.json()["turn"]
        lookup = "failed"
        checked = owner.get(receipt, params=params)
        assert checked.status_code == 200 and checked.json()["status"] == "failed"
        failed = checked.json()["turn"]
        assert failed["error_code"] == "provider_error" and failed["answer"] is None
        assert failed["question"] == row["question"] and failed["operation_id"] == first
        assert failed["executed_mode"] == "knowledge" and failed["generation_origin"] == "isolated"
        count = len(methods)
        assert owner.get(receipt, params=params).json() == checked.json()
        assert submit(root, first_wire["question"], first).json()["created"] is False
        assert owner.post(f"{root}/followups/{row['id']}/retry", headers={"Idempotency-Key": str(uuid.uuid4())},
                          json=params).status_code == 409
        assert len(methods) == count
        assert submit(root, empty_wire["question"], empty).json()["created"] is True
        new_turn, original = owner.get(root + "/record-followups").json()["items"]
        assert new_turn["operation_id"] == empty and new_turn["status"] == "succeeded"
        assert original["id"] == failed["id"] and original["error_code"] == "provider_error"
        assert [request["operation_id"] for request in wire_log] == [first, empty]
        return
    assert owner.get(receipt, params=params).json()["status"] == "succeeded"
    assert owner.get(receipt, params=params).json()["status"] == "succeeded"
    version = owner.post(root + "/revisions", json={
        "base_revision_id": None, "source_digest": owner.get(root + "/revision-head").json()["source_digest"],
        "items": {f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)}, "note": "合成正文版本",
    }, headers={"Idempotency-Key": str(uuid.uuid4())})
    assert version.status_code == 201, version.text
    assert submit(root, child_wire["question"], child, first, base=version.json()["revision"]["id"]).status_code == 422
    record = owner.get(root).json()["record_id"]
    rerun = owner.post(f"/api/image-records/{record}/runs", json={"expected_run_id": run},
                       headers={"Idempotency-Key": str(uuid.uuid4())}).raise_for_status().json()["id"]
    assert rerun != run
    original_services = ctx["app"].state.generation_services
    test_grants = [
        Grant(actor, extra, "knowledge", purpose, digest, until) for extra in (other_run, rerun)
        for purpose, digest in (
            ("revisit", ""), ("followup", approval_digest(child_wire)),
        )
    ]
    ctx["app"].state.generation_services = replace(
        original_services, grants=GrantBook(test_grants),
        five_label_targets=frozenset({(actor, extra) for extra in (run, other_run, rerun)}),
    )
    for target in (other_run, rerun):
        response = submit(f"/api/research-runs/{target}", child_wire["question"], child, first)
        assert response.status_code == 422, response.text
    ctx["app"].state.generation_services = original_services
    assert submit(root, child_wire["question"], child).status_code == 202
    assert submit(root, empty_wire["question"], empty).status_code == 202
    assert submit(root, "此问题含未授权私人信息", personal).status_code == 202
    items = owner.get(root + "/record-followups").json()["items"]
    assert [item["operation_id"] for item in items] == [personal, empty, child, first]
    history = owner.get(f"/api/research-runs/{rerun}/record-followups").json()["items"]
    assert history == items and all(item["run_id"] == run for item in history)
    assert owner.get(f"{other}/record-followups").json()["items"] == []
    assert items[0]["status"] == "failed" and items[0]["error_code"] == "not_authorized"
    assert items[1]["answer"]["zero_hits"]
    assert items[-1]["answer"]["literature"]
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
    assert remote_result(client, binding, operation) == (None, "receipt_pending")
    current_example = "failed"
    assert remote_result(client, binding, operation) == (None, "invalid_output")
    examples["failed"] = {**examples["failed"], "error_code": "UPSTREAM_UNAVAILABLE"}
    assert remote_result(client, binding, operation) == (None, "provider_error")


def test_first_use_learning_in_one_record_with_scoped_qwen_and_signed_knowledge(ctx):
    from datetime import UTC, datetime, timedelta

    from medical_vision_api.e3_pilot_transport import QueryKeys
    from medical_vision_api.explainer import ExplainerConfig
    from medical_vision_api.research_generation import (
        GenerationServices,
        Grant,
        GrantBook,
        QwenAdapter,
        payload_digest,
    )
    from medical_vision_api.vision_knowledge import KnowledgeClient, approval_digest

    client, stranger = ctx["a"], ctx["b"]
    run, unrelated, _ = ctx["runs"]
    owner = client.get("/api/auth/me").json()["id"]
    root = f"/api/research-runs/{run}"
    unrelated_root = f"/api/research-runs/{unrelated}"
    definition, criterion, measurement = ("什么是肿块", "多大才算肿块", "那这张有多大？")
    publisher = "https://link.springer.com/chapter/10.1007/978-3-030-11149-6_5"

    def request_turn(at, question, mode="local", base="machine"):
        key = str(uuid.uuid4())
        result = client.post(at + "/followups", headers={"Idempotency-Key": key}, json={
            "base": base, "question": question, "mode": mode,
            **({"generation_contract": "five-label-v1"} if mode != "local" else {}),
        })
        if result.status_code != 202:
            return result
        return next(row for row in client.get(at + "/record-followups").json()["items"] if row["operation_id"] == key)

    no_service = client.get(root + "/followup-modes").json()
    assert no_service["modes"] == {"qwen": "not_configured", "knowledge": "not_configured"}
    local = request_turn(root, definition)
    assert local["answer"]["references"] == ["K5"] and "局灶性团块" in local["answer"]["text"]
    assert "0.9000" not in local["answer"]["text"]
    common = request_turn(root, criterion)
    assert common["answer"]["references"] == ["K6"] and "大于 3 厘米（30 毫米）" in common["answer"]["text"]
    source_url = f"{root}/followups/{common['id']}/knowledge/K6"
    response = client.get(source_url).json()["snapshot"]
    assert response["entry"]["source"]["url"] == publisher
    assert "measuring >3 cm" in response["entry"]["excerpt"]["text"]
    assert stranger.get(source_url).status_code == 404
    saved = client.post(root + "/summary-sources", json={
        "kind": "knowledge", "base": "machine", "turn_id": common["id"], "reference": "K6",
    }).raise_for_status().json()["source"]
    assert saved["knowledge_refs"] == [response]
    here = request_turn(root, measurement)
    assert "没有影像尺寸或直径的测量值" in here["answer"]["text"] and here["answer"]["references"] == ["E5"]
    assert "厘米" not in here["answer"]["text"]
    assert request_turn(root, "那多大才算？")["answer"]["references"] == ["K6"]
    assert request_turn(unrelated_root, "那多大才算？")["answer"]["references"] == []
    assert request_turn(root, "什么是气胸")["answer"]["references"] == ["K4"]
    missing = request_turn(root, "多大才算气胸")
    assert "没有给出「气胸」可引用的尺寸界限" in missing["answer"]["text"]
    assert missing["answer"]["references"] == ["K4"]

    qwen_wire = {"question": definition, "evidence": [evidence_items([None] * 5)[4]]}
    qwen_size_wire = {**qwen_wire, "question": criterion}
    rag_wire = {"question": definition, "labels": ["E5"]}
    rag_size_wire = {**rag_wire, "question": criterion}
    calls = []
    formal = json.loads((Path(__file__).parent / "fixtures/vision-knowledge-v66-contract.json").read_bytes())
    receipt = formal["response_examples"]["complete"]
    source = dict(formal["response_examples"]["citation_get"])
    excerpt = source.pop("excerpt")
    source.pop("operation_id")
    source.pop("citation_id")
    source.update(label="E5", title="合成 E5 学习资料")
    saved_citations = {}
    qwen_comparator, rag_case = ">", "approved"
    supported_excerpt = "A mass is defined as an opacity (solid or partly solid) measuring >3 cm"

    def fake_qwen(request):
        messages = json.loads(request.content)["messages"]
        payload = json.loads(messages[1]["content"])
        if payload["question"] == criterion:
            assert "严格比较符" in messages[0]["content"] and payload == qwen_size_wire
            calls.append("qwen-size")
            answer = {"kind": "term_size", "reference": "E5", "comparator": qwen_comparator, "value": 30,
                      "unit": "mm", "scope": "pulmonary-imaging-terminology"}
        else:
            assert "通用术语" in messages[0]["content"] and payload == qwen_wire
            calls.append("qwen-definition")
            answer = {"kind": "concepts", "concepts": [{"reference": "E5", "text": "合成术语说明。"}], "literature": []}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer)}}]})

    def fake_knowledge(request):
        assert request.headers["x-vision-actor"] != owner and request.headers["x-vision-run"] != run
        if request.method == "POST":
            payload = json.loads(request.content)
            operation = payload.pop("operation_id")
            threshold = payload["question"] == criterion
            assert payload == (rag_size_wire if threshold else rag_wire)
            calls.append("knowledge-size" if threshold else "knowledge-definition")
            operation_receipt = {**receipt, "operation_id": operation, "parent_operation_id": payload.get("parent_operation_id"),
                                 "retrieval_executed": True, "retrieval_source": "milvus"}
            if threshold and rag_case == "no_hit":
                return httpx.Response(200, json={**operation_receipt, "citations": [], "retrieval_status": "no_hit",
                                                 "provider_admissions": 0, "response": "没有引文，但据说约 25 毫米。"})
            answer = "根据获准合成资料的术语说明。 [来源1]"
            passage = excerpt
            meta = dict(source)
            if threshold:
                answer = "局灶性肺部阴影直径大于 30 毫米时称为肿块。 [来源1]"
                passage = supported_excerpt
                meta.update(source_url=publisher, title="CT Diagnosis and Management of Focal Lung Disease")
                if rag_case == "wrong_comparator":
                    answer = "局灶性肺部阴影直径 ≥30 毫米时称为肿块。 [来源1]"
                if rag_case == "wrong_passage":
                    passage = "A mass is defined as an opacity measuring ≥3 cm."
                if rag_case == "unapproved_source":
                    meta["source_url"] = "https://example.org/other-source"
            meta["excerpt_sha256"] = hashlib.sha256(passage.encode()).hexdigest()
            signed_bytes = json.dumps([operation, meta], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
            signed_source = {**meta, "citation_id": hashlib.sha256(signed_bytes).hexdigest()}
            saved_citations[operation] = (signed_source, passage)
            return httpx.Response(200, json={**operation_receipt, "response": answer,
                                           "answer_sha256": hashlib.sha256(answer.encode()).hexdigest(),
                                           "citations": [signed_source]})
        operation, citation_id = request.url.path.split("/")[-3::2]
        signed_source, passage = saved_citations[operation]
        assert citation_id == signed_source["citation_id"]
        calls.append("source")
        return httpx.Response(200, json={**signed_source, "operation_id": operation, "excerpt": passage})

    until = datetime.now(UTC) + timedelta(minutes=3)
    services = GenerationServices(
        GrantBook([
            Grant(owner, run, "qwen", "followup", payload_digest(qwen_wire), until),
            Grant(owner, run, "knowledge", "followup", approval_digest(rag_wire), until),
            Grant(owner, run, "knowledge", "revisit", "", until),
            *[Grant(owner, run, "qwen", "followup", payload_digest(qwen_size_wire), until) for _ in range(2)],
            *[Grant(owner, run, "knowledge", "followup",
                    approval_digest(rag_size_wire), until) for _ in range(5)],
        ]),
        qwen=QwenAdapter(ExplainerConfig("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen3.8-flash", "fixture"),
                         transport=httpx.MockTransport(fake_qwen)),
        five_label_followups=True,
        five_label_targets=frozenset({(owner, run), (owner, unrelated)}),
        vision_knowledge=KnowledgeClient(
            QueryKeys("isolated-first-use", b"s"*32, b"t"*32, frozenset({uuid.UUID(owner)}), 53761),
            httpx.MockTransport(fake_knowledge),
        ),
    )
    ctx["app"].state.generation_services = services
    assert client.get(root + "/followup-modes").json()["modes"] == {"qwen": "isolated", "knowledge": "isolated"}
    assert client.get(unrelated_root + "/followup-modes").json()["modes"] == {
        "qwen": "approval_required", "knowledge": "approval_required",
    }
    qwen = request_turn(root, definition, "qwen")
    closed_size = request_turn(root, criterion, "qwen")
    def measurement_after_online():
        before = calls[:]
        measured = request_turn(root, measurement)
        assert "executed_mode" not in measured and measured["answer"]["focus"] == "E5"
        assert measured["answer"]["references"] == ["E5"]
        assert "本图结果" in measured["answer"]["text"]
        assert "没有影像尺寸或直径的测量值" in measured["answer"]["text"]
        evidence = client.get(root + "/followup-sources/E5", params={
            "base": "machine", "body_key": measured["body_key"],
        }).raise_for_status().json()
        assert evidence["evidence"]["reference"] == "E5" and evidence["run_id"] == run
        assert calls == before

    measurement_after_online()
    rag = request_turn(root, definition, "knowledge")
    open_size = request_turn(root, criterion, "knowledge")
    measurement_after_online()
    assert request_turn(unrelated_root, measurement)["answer"]["focus"] is None
    revised = client.post(root + "/revisions", json={
        "base_revision_id": None, "source_digest": client.get(root + "/revision-head").json()["source_digest"],
        "items": {f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)}, "note": "隔离正文",
    }, headers={"Idempotency-Key": str(uuid.uuid4())}).raise_for_status().json()["revision"]["id"]
    assert request_turn(root, measurement, base=revised)["answer"]["focus"] is None
    assert [(row["executed_mode"], row["generation_origin"]) for row in (qwen, closed_size, rag, open_size)] == [
        ("qwen", "isolated"), ("qwen", "isolated"), ("knowledge", "isolated"), ("knowledge", "isolated"),
    ]
    assert closed_size["answer"]["references"] == ["K6"]
    assert open_size["answer"]["literature"][0]["url"] == publisher
    assert "严格大于 30 mm" in open_size["answer"]["text"]
    for record, expected in ((rag, excerpt), (open_size, supported_excerpt)):
        citation = record["answer"]["literature"][0]
        source_path = f"{root}/followups/{record['id']}/literature/{citation['id']}"
        found = client.get(source_path, params={"base": "machine", "body_key": record["body_key"]})
        assert found.json()["citation"]["excerpt"] == expected
    qwen_comparator = ">="
    failed = request_turn(root, criterion, "qwen")
    assert (failed["status"], failed["error_code"], failed["answer"]) == ("failed", "invalid_output", None)
    for rag_case in ("wrong_comparator", "wrong_passage", "unapproved_source"):
        failed = request_turn(root, criterion, "knowledge")
        assert (failed["status"], failed["error_code"], failed["answer"]) == ("failed", "invalid_output", None)
    rag_case = "no_hit"
    insufficient = request_turn(root, criterion, "knowledge")
    assert insufficient["answer"]["zero_hits"] and not insufficient["answer"]["literature"]
    assert "缺少可引用的尺寸界限" in insufficient["answer"]["text"]
    assert "25" not in insufficient["answer"]["text"]
    before = calls[:]
    for mode in ("qwen", "knowledge"):
        assert request_turn(root, measurement, mode).status_code == 422
        turn = request_turn(root, measurement)
        assert "executed_mode" not in turn and not turn["answer"]["references"]
    assert calls == before
    assert calls[:5] == ["qwen-definition", "qwen-size", "knowledge-definition", "knowledge-size", "source"]
    assert client.get(source_url).json()["snapshot"] == response


def test_qwen_definition_rejection_is_sanitized_in_storage_and_duplicate_does_not_send(ctx):
    from datetime import UTC, datetime, timedelta

    from medical_vision_api.explainer import ExplainerConfig
    from medical_vision_api.research_generation import (
        GenerationServices,
        Grant,
        GrantBook,
        QwenAdapter,
        payload_digest,
    )

    owner = ctx["a"].get("/api/auth/me").json()["id"]
    run = ctx["runs"][0]
    payload = {"question": "什么是肿块", "evidence": [evidence_items([None] * 5)[4]]}
    responses = [
        ({"finish_reason": "length", "message": {"content": "constructed-outside-log"}}, "provider_finish"),
        ({"finish_reason": "stop", "message": {"content": "{constructed-outside-log"}}, "provider_content_json"),
        ({"finish_reason": "stop", "message": {"content": json.dumps({
            "kind": "concepts", "concepts": [{"reference": "E5", "text": "肿块大于 3 cm。"}], "literature": [],
        })}}, "concept_number"),
    ]
    seen = []

    def provider(request):
        messages = json.loads(request.content)["messages"]
        assert json.loads(messages[1]["content"]) == payload
        assert "尺寸界限留给专门追问" in messages[0]["content"]
        pick = len(seen)
        seen.append(pick)
        return httpx.Response(200, json={"choices": [responses[pick][0]]})

    until = datetime.now(UTC) + timedelta(minutes=1)
    services = GenerationServices(
        GrantBook(Grant(owner, run, "qwen", "followup", payload_digest(payload), until) for _ in responses),
        qwen=QwenAdapter(
            ExplainerConfig("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen3.8-flash", "fixture"),
            transport=httpx.MockTransport(provider),
        ),
        five_label_followups=True, five_label_targets=frozenset({(owner, run)}),
    )
    ctx["app"].state.generation_services = services
    root = f"/api/research-runs/{run}/followups"
    request_body = {"base": "machine", "mode": "qwen", "generation_contract": "five-label-v1",
                    "question": payload["question"]}
    for _, expected in responses:
        headers = {"Idempotency-Key": str(uuid.uuid4())}
        sent = ctx["a"].post(root, headers=headers, json=request_body).raise_for_status().json()
        assert ctx["a"].post(root, headers=headers, json=request_body).json() == {
            "id": sent["id"], "created": False,
        }
        with ctx["engine"].connect() as conn:
            status, public, answer, revision = conn.execute(text("""
                SELECT status,error_code,answer,generation FROM vision_followup_turns WHERE id=:id
            """), {"id": sent["id"]}).one()
        assert (status, public, answer) == ("failed", "invalid_output", None)
        assert revision == {
            "contract": "five-label-v1", "payload": payload, "origin": "isolated",
            "executed_mode": "qwen", "rejection_detail": expected,
        }
        rows = ctx["a"].get(root).json()["items"]
        assert "rejection_detail" not in next(row for row in rows if row["id"] == sent["id"])
    assert seen == [0, 1, 2]


@pytest.mark.parametrize("disallowed", [
    "至少 30 毫米", "大于等于 3 厘米", "≥30 mm", "3 cm 及以上", "30 毫米以上",
    "30mm 及其以上", "三十毫米以上", "3 cm（即 30 毫米）及以上", "未超过 3 厘米", "大于 20 毫米",
])
def test_size_claim_rejects_inclusive_or_mismatched_boundary_even_with_strict_claim(disallowed):
    from medical_vision_api.vision_knowledge import validated_size_text

    assert validated_size_text(f"直径大于 3 厘米。另一界限为{disallowed}。") is None
    assert validated_size_text("直径严格大于 3 厘米。以上内容仅供健康科普。") is not None


@pytest.mark.parametrize("frozen", [False, True], ids=["constructed-matrix", "frozen-exact-bytes"])
def test_failed_threshold_recovers_original_signed_receipt_only(ctx, frozen):
    from dataclasses import replace
    from datetime import UTC, datetime, timedelta

    from medical_vision_api.e3_pilot_transport import QueryKeys
    from medical_vision_api.mass_size import MASS_SIZE
    from medical_vision_api.research_generation import (
        GenerationServices,
        Grant,
        GrantBook,
    )
    from medical_vision_api.vision_knowledge import KnowledgeClient, approval_digest

    client, stranger = ctx["a"], ctx["b"]
    run, unrelated, _ = ctx["runs"]
    owner = client.get("/api/auth/me").json()["id"]
    root = f"/api/research-runs/{run}"
    base = "machine"
    body_key = client.get(root + "/followups").json()["body_key"]
    question = "多大才算肿块"
    formal = json.loads((Path(__file__).parent / "fixtures/vision-knowledge-v66-contract.json").read_bytes())
    if frozen:
        fixture_dir = os.environ.get("VISION_THRESHOLD_RECEIPT_FIXTURES")
        if not fixture_dir:
            pytest.skip("requires approved, locally frozen threshold receipts")
        folder = Path(fixture_dir)
        raw_receipt, raw_citation = [(folder / f"owner-knowledge-threshold-original-{name}.json").read_bytes()
                                    for name in ("upstream", "citation")]
        receipt, metadata = json.loads(raw_receipt), json.loads(raw_citation)
        op = uuid.UUID(receipt["operation_id"])
        parent = uuid.UUID(receipt["parent_operation_id"])
    else:
        op, parent = uuid.uuid4(), uuid.uuid4()
        excerpt = MASS_SIZE["excerpt"]["text"]
        meta = {k: v for k, v in formal["response_examples"]["citation_get"].items()
                if k not in {"operation_id", "citation_id", "excerpt"}}
        meta.update(label="E5", source_url=MASS_SIZE["source"]["url"],
                    excerpt_sha256=hashlib.sha256(excerpt.encode()).hexdigest())
        digest = hashlib.sha256(json.dumps([str(op), meta], sort_keys=True, ensure_ascii=False,
                                           separators=(",", ":")).encode()).hexdigest()
        source = meta | {"citation_id": digest}
        metadata = source | {"operation_id": str(op), "excerpt": excerpt}
        answer = "肺部术语界限大于 3 厘米。 [来源1]\n\n以上内容仅供健康科普。"
        receipt = formal["response_examples"]["complete"] | {
            "operation_id": str(op), "parent_operation_id": str(parent), "response": answer,
            "answer_sha256": hashlib.sha256(answer.encode()).hexdigest(), "citations": [source],
            "retrieval_executed": False, "retrieval_source": "parent_recheck",
        }
        raw_receipt, raw_citation = json.dumps(receipt).encode(), json.dumps(metadata).encode()

    calls = []
    scenario = "valid"
    receipt_path = f"/api/v1/vision-knowledge/operations/{op}"
    citation_path = f"{receipt_path}/citations/{metadata['citation_id']}"

    def provider(request):
        assert request.method == "GET" and request.content == b""
        assert request.url.port == 53761 and not request.url.query
        for field, value in scope.items():
            assert request.headers[f"x-vision-{field}"] == value
        calls.append(request.url.path)
        if request.url.path == receipt_path:
            if scenario == "denied":
                return httpx.Response(403)
            if scenario == "wrong_operation":
                return httpx.Response(200, json=receipt | {"operation_id": str(uuid.uuid4())})
            if scenario == "wrong_parent":
                return httpx.Response(200, json=receipt | {"parent_operation_id": str(uuid.uuid4())})
            if scenario == "source_missing":
                return httpx.Response(200, json=receipt | {"citations": []})
            if scenario == "no_hit":
                return httpx.Response(200, json=receipt | {"citations": [], "provider_admissions": 0, "retrieval_status": "no_hit"})
            return httpx.Response(200, content=raw_receipt)
        assert request.url.path == citation_path
        if scenario == "changed_excerpt":
            return httpx.Response(200, json=metadata | {"excerpt": "替换的原文。"})
        return httpx.Response(200, content=raw_citation)

    service_client = KnowledgeClient(
        QueryKeys("isolated-receipt", b"s" * 32, b"t" * 32, frozenset({uuid.UUID(owner)}), 53761),
        httpx.MockTransport(provider),
    )
    owner_id, run_id = uuid.UUID(owner), uuid.UUID(run)
    record = client.get(root).json()["record_id"]
    scope = service_client.scope(owner_id, record, run_id, body_key)
    until = datetime.now(UTC) + timedelta(minutes=3)
    services = GenerationServices(
        GrantBook([Grant(owner, run, "knowledge", "revisit", "", until)]),
        five_label_followups=True, five_label_targets=frozenset({(owner, run)}), vision_knowledge=service_client,
    )
    ctx["app"].state.generation_services = services
    parent_payload = {"operation_id": str(parent), "question": "什么是肿块", "labels": ["E5"]}
    parent_binding = {"scope": scope, "payload": parent_payload, "parent_digest": None, "dispatched": True}
    binding = {
        "scope": scope, "dispatched": True, "parent_digest": approval_digest(parent_payload),
        "payload": {"operation_id": str(op), "question": question, "labels": ["E5"], "parent_operation_id": str(parent)},
    }
    turn, first = uuid.uuid4(), uuid.uuid4()
    previous_finished_at = datetime.now(UTC) - timedelta(minutes=2)

    def insert(turn_id, op_id, binding, status, answer=None, error=None):
        generation = {"contract": "five-label-v1", "vision_knowledge": binding, "executed_mode": "knowledge", "origin": "isolated"}
        with ctx["engine"].begin() as conn:
            conn.execute(text("""
                INSERT INTO vision_followup_turns
                    (id,operation_id,owner_id,run_id,body_key,fingerprint,question,status,answer,error_code,
                     requested_mode,generation,finished_at)
                VALUES (:id,:op,:owner,:run,:body,:fingerprint,:question,:status,CAST(:answer AS jsonb),:error,
                        'knowledge',CAST(:generation AS jsonb),:finished)
            """), {"id": turn_id, "op": op_id, "owner": owner, "run": run, "body": body_key,
                   "fingerprint": hashlib.sha256(str(op_id).encode()).hexdigest(), "question": binding["payload"]["question"],
                   "status": status, "answer": json.dumps(answer) if answer is not None else None,
                   "error": error, "generation": json.dumps(generation), "finished": previous_finished_at})

    insert(first, parent, parent_binding, "succeeded", {"text": "冻结首轮。", "references": [], "zero_hits": False})
    insert(turn, op, binding, "failed", error="invalid_output")
    params = {"base": base, "body_key": body_key}
    path = f"{root}/followup-receipts/{op}"
    action = {"X-Vision-Receipt-Action": "recover-failed"}
    recover = params | {"recover_failed": "true"}
    ordinary = client.get(path, params=params).json()
    assert ordinary["status"] == "failed" and ordinary["turn"]["can_recover_receipt"]
    assert client.get(path, params=recover).status_code == 403
    assert stranger.get(path, params=recover, headers=action).status_code == 404
    assert client.get(path.replace(run, unrelated), params=recover, headers=action).status_code in (404, 409)
    assert client.get(path, params=recover | {"body_key": "wrong"}, headers=action).status_code == 409
    assert not calls

    if not frozen:
        with ctx["engine"].begin() as conn:
            conn.execute(text("""
                UPDATE vision_followup_turns SET generation=jsonb_set(generation, '{vision_knowledge,dispatched}', 'false')
                WHERE id=:id
            """), {"id": turn})
        assert client.get(path, params=recover, headers=action).status_code == 409
        with ctx["engine"].begin() as conn:
            conn.execute(text("""
                UPDATE vision_followup_turns SET generation=jsonb_set(generation, '{vision_knowledge,dispatched}', 'true')
                WHERE id=:id
            """), {"id": turn})
        assert client.get(path.replace(str(op), str(parent)), params=recover, headers=action).status_code == 409
        ctx["app"].state.generation_services = replace(services, grants=GrantBook())
        assert client.get(path, params=recover, headers=action).status_code == 403
        ctx["app"].state.generation_services = services
        with ctx["engine"].begin() as conn:
            conn.execute(text("UPDATE vision_followup_turns SET deleted=true WHERE id=:id"), {"id": first})
        assert client.get(path, params=recover, headers=action).status_code == 409
        assert not calls
        with ctx["engine"].begin() as conn:
            conn.execute(text("UPDATE vision_followup_turns SET deleted=false WHERE id=:id"), {"id": first})
        for scenario in ("wrong_operation", "wrong_parent", "source_missing", "no_hit", "changed_excerpt"):
            invalid = client.get(path, params=recover, headers=action).raise_for_status().json()
            assert invalid["status"] == "failed" and invalid["turn"]["error_code"] == "invalid_output"
            assert "receipt_recovery" not in invalid["turn"]
        scenario = "denied"
        assert client.get(path, params=recover, headers=action).status_code == 403
        with ctx["engine"].connect() as conn:
            assert conn.execute(text("SELECT finished_at FROM vision_followup_turns WHERE id=:id"),
                                {"id": turn}).scalar_one() == previous_finished_at
        calls.clear()

    scenario = "valid"
    result = client.get(path, params=recover, headers=action).raise_for_status().json()["turn"]
    assert result["id"] == str(turn) and result["operation_id"] == str(op)
    assert result["status"] == "succeeded" and result["error_code"] is None
    assert result["receipt_recovery"]["original_error_code"] == "invalid_output"
    assert datetime.fromisoformat(result["receipt_recovery"]["original_finished_at"]) == previous_finished_at
    assert "据本轮引用整理" in result["answer"]["text"]
    assert "严格大于 30 mm" in result["answer"]["text"] and "恰好 30 mm 未达到" in result["answer"]["text"]
    assert "生成建议" not in result["answer"]["text"]
    cite_url = f"{root}/followups/{turn}/literature/{metadata['citation_id']}"
    assert client.get(cite_url, params=params).raise_for_status().json()["citation"]["excerpt"] == metadata["excerpt"]
    assert client.get(path, params=recover, headers=action).json()["turn"] == result
    assert calls == [receipt_path, citation_path, citation_path]
    assert len(client.get(root + "/record-followups").json()["items"]) == 2


def test_ordinary_natural_followups_use_local_sources_in_two_records(ctx):
    client, stranger = ctx["a"], ctx["b"]
    first, second = [f"/api/research-runs/{run}" for run in ctx["runs"][:2]]
    assert client.get(first + "/followup-modes").json()["modes"] == {
        "qwen": "not_configured", "knowledge": "not_configured",
    }

    def local(path, question, refs, fragment):
        key = str(uuid.uuid4())
        assert send(client, path, question, key=key).status_code == 202
        turns = client.get(path + "/record-followups").json()["items"]
        turn = next(row for row in turns if row["operation_id"] == key)
        answer = turn["answer"]
        assert turn.get("executed_mode") is None
        assert answer["references"] == refs and fragment in answer["text"]
        assert "模型分数为" not in answer["text"]
        return turn

    assert send(client, first, "E1 分数的含义是什么？").status_code == 202
    local(first, "能说说胸腔积液是怎么回事吗？", ["K3"], "液体积聚")
    local(second, "气胸是怎么回事？", ["K4"], "异常积聚空气")
    local(second, "肿块跟肺小结节怎么区分？", ["K6"], "无法核对完整区别")
    local(first, "气胸和胸腔积液是什么？", ["K4", "K3"], "异常积聚空气")
    local(first, "什么是肺炎？", [], "没有找到能回答该术语的资料")
    turn = local(second, "我需要知道气胸的症状", ["K7"], "胸痛、气短和咳嗽")
    source = f"{second}/followups/{turn['id']}/knowledge/K7"
    assert client.get(source).json()["snapshot"]["entry"]["source"]["url"] == "https://www.nhlbi.nih.gov/health/pleural-disorders"
    assert stranger.get(source).status_code == 404
    local(second, "我最近胸痛气短，会是气胸吗？", [], "无法判断个人症状")
    local(second, "这张胸片能诊断气胸吗？", [], "无法判断个人症状")
    local(second, "气胸怎么治疗？", ["E4"], "超出")
    local(second, "我需要知道肿块的症状", [], "没有可核对的对应症状资料")


def test_public_teaching_retains_qualifiers_and_rejects_private_or_unsupported_prose():
    from medical_vision_api.public_learning import public_question
    from medical_vision_api.teaching_answer import (
        public_sources,
        teaching_failure,
        validated_teaching,
    )

    question = "胸腔积液和气胸在侧卧位的影像征象有什么不同？"
    rebuilt, labels = public_question(question, ["E3", "E4"], mode="qwen")
    assert "侧卧位" in rebuilt and "和" in rebuilt and labels == ["E3", "E4"]
    compound = "气胸的症状有哪些，为什么可能气短？"
    assert public_question(compound, ["E4"], mode="qwen") is not None
    assert public_question(compound, ["E4"], mode="knowledge") == public_question(compound, ["E4"], mode="qwen")
    assert public_question("这张胸片上的气胸多大？", ["E4"], mode="knowledge") is None
    for extra in ("张敏，病历号940982", "本人气短", "这张图说是气胸", "电话08888", "李某来问"):
        assert public_question(f"气胸是什么？{extra}", ["E4"], mode="qwen") is None
    sources = public_sources("气胸有什么常见症状？", ["E4"])
    for wording in ("气胸时，咳嗽、胸部疼痛以及呼吸困难都可能出现。",
                    "胸口疼痛和气促也可出现，咳嗽也是常见表现。",
                    "根据 NHLBI 资料，气胸的常见表现包括胸痛、呼吸困难和咳嗽。[K7]",
                    "气胸可能伴有胸痛、气短和咳嗽。这些症状也可见于其他情况。",
                    "换个角度说，气胸有时会让人胸口发疼、喘不上气，还可能咳嗽。",
                    "气胸不一定会胸痛，也可能只感觉气短。",
                    "气胸可能伴有胸痛和咳嗽，但并非人人都会出现这些症状。"):
        answer = {"kind": "education", "text": wording, "references": ["K7"]}
        assert teaching_failure(answer, sources) is None
        assert validated_teaching(answer, sources)["text"] == wording
    approved = {"kind": "education", "text": "气胸可能伴有胸痛、气短和咳嗽。", "references": ["K7"]}
    assert teaching_failure(approved | {"references": ["K9"]}, sources) == "references"
    for wording, category in (
        ("你这张胸片有气胸。", "individual"),
        ("当前影像提示气胸。", "individual"),
        ("姓名张某有胸痛和咳嗽。", "individual"),
        ("气短应当使用药物治疗。", "advice"),
        ("诊断为气胸可能伴有咳嗽。", "advice"),
        ("胸痛的概率为50%。", "numeric"),
        ("1.5厘米的变化。", "numeric"),
        ("1. 五成的人胸痛。", "numeric"),
        ("5. 毫升。", "numeric"),
        ("①毫升。", "numeric"),
        ("五厘米。", "numeric"),
        ("Pneumothorax 可能伴有咳嗽。", "ascii_format"),
        ("咳嗽或气短（K9）。", "references"),
        ("气胸一定会胸痛。", "facts"),
        ("气胸必有胸痛。", "facts"),
        ("气胸患者人人都会咳嗽。", "facts"),
        ("气胸不一定会胸痛，但肯定必有咳嗽。", "facts"),
    ):
        assert teaching_failure(approved | {"text": wording}, sources) == category

    for marker in ("1. ", "１．", "1、", "（１）", "① "):
        text = f"{marker}常见症状（K7）\n气胸不一定会胸痛，也可能气短和咳嗽。"
        answer = approved | {"text": text}
        assert teaching_failure(answer, sources) is None
        assert validated_teaching(answer, sources)["text"] == text
    styled = "**1. 常见症状（K7）**\n气胸不一定会胸痛，也可能气短和咳嗽。"
    assert teaching_failure(approved | {"text": styled}, sources) is None
    assert teaching_failure(approved | {"text": "气胸不会有胸痛，也不会有咳嗽。"}, sources) == "facts"
    assert teaching_failure(approved | {"text": "气胸是液体积聚。"}, sources) == "facts"
    assert teaching_failure({"kind": "no_evidence", "text": None, "references": []}, sources) == "no_evidence"
    assert teaching_failure(approved | {"references": []}, sources) == "references"


def test_teaching_public_terms_require_a_cited_source():
    from medical_vision_api.teaching_answer import (
        public_sources,
        teaching_failure,
        validated_teaching,
    )

    sources = public_sources("心影增大与气胸的症状有什么不同？", ["E2", "E4"])
    for phrase in ("X 光", "X 射线", "X线", "Ｘ 光", "X-ray"):
        text = f"{phrase}胸片上心影看起来偏大，并不等同于心脏本身变大。投照方式和呼吸相位会影响心胸比（CTR）。[K2]"
        output = {"kind": "education", "text": text, "references": ["K2"]}
        assert teaching_failure(output, sources) is None
        assert validated_teaching(output, sources)["text"] == text
    assert teaching_failure(output | {"text": "该资料比较了胸片的心胸比（CTR）和 CT。"}, sources) is None
    assert teaching_failure(output | {"text": "CTR 可能受投照影响。气胸可伴咳嗽。", "references": ["K7"]},
                            sources) == "ascii_format"
    for text, reason in (
        ("额外标注 ABC，心胸比可能受投照影响。", "ascii_format"),
        ("见 https://CTR.CT 的说明。", "ascii_format"),
        ("心胸比资料见 [CTR](CT)。", "ascii_format"),
        ("索引 CTR.K2。", "ascii_format"),
        ("请看 CTR@CT。", "individual"),
        ("账号 CTR。", "individual"),
        ("CTR 为 0.55。", "numeric"),
        ("心胸比达到零点五。", "numeric"),
        ("CTR 为一。", "numeric"),
        ("投照方式会影响心胸比。[K7]", "references"),
    ):
        assert teaching_failure(output | {"text": text}, sources) == reason


@pytest.mark.parametrize("question", [
    "胸腔积液里的液体在身体的什么位置？",
    "胸膜腔积液的液体一般积在哪个部位？",
    "胸腔积液是积在肺的外面吗？",
    "讲讲胸腔积液的解剖位置。",
])
def test_effusion_location_is_public_anatomy_not_image_localization(question):
    import unicodedata

    from medical_vision_api.followup_knowledge import answer_question
    from medical_vision_api.public_learning import public_question

    cooked = unicodedata.normalize("NFKC", question)
    for mode in ("qwen", "knowledge"):
        assert public_question(question, ["E3"], mode=mode) == (cooked, ["E3"])
    answer = answer_question(question, [], "E4", "fixture")
    assert answer["references"] == ["K3"] and answer["focus"] == "E3"
    assert "胸膜腔" in answer["text"] and "肺与胸壁之间" in answer["text"]


def test_effusion_source_followups_do_not_get_classified_as_anatomy():
    from medical_vision_api.followup_knowledge import answer_question
    from medical_vision_api.public_learning import (
        canonical_learning,
        effusion_location_question,
        public_question,
    )

    for phrase, refs in (
        ("这个位置的出处在哪？", []),
        ("出处在哪里？", []),
        ("可以看看这段解剖说明的原文吗？", []),
        ("能告诉我这段解剖说明的出处吗？", []),
        ("这段位置说明出自哪篇、哪一段？", []),
        ("上轮关于位置的解剖说明来自哪篇文章、哪一段？", []),
        ("出处", []),
        ("胸腔积液的出处在哪里？", ["E3"]),
        ("胸腔积液的出处是什么？", ["E3"]),
    ):
        assert not effusion_location_question(phrase, ["E3"])
        assert canonical_learning(phrase, refs, mode="knowledge") is None
        assert public_question(phrase, refs, mode="knowledge") is None
        assert public_question(phrase, refs, mode="qwen", inherited=["E3"]) is None
        assert public_question(phrase, refs, mode="knowledge", inherited=["E3"])[1] == ["E3"]
        if refs:
            assert public_question(phrase, refs, mode="knowledge", inherited=["E4"]) is None
        answer = answer_question(phrase, [], "E4", "fixture")
        assert "没有可核对的对应出处" in answer["text"] and "knowledge_refs" not in answer
    assert public_question("气胸的出处在哪里？", ["E4"], mode="knowledge", inherited=["E4"])[1] == ["E4"]
    assert public_question("气胸的出处在哪里？", ["E4"], mode="knowledge", inherited=["E3"]) is None


@pytest.mark.parametrize("ctx", [("user", "admin"), ("admin", "user")], indirect=True, ids=["user-owner", "admin-owner"])
@pytest.mark.parametrize("production", [False, True], ids=["loopback", "production-https"])
def test_invited_learning_canonical_wires_two_records_and_revocation(ctx, tmp_path, monkeypatch, production):
    import hmac
    import unicodedata
    from datetime import UTC, datetime

    from medical_vision_api import followups, research_generation
    from medical_vision_api.invited_learning import load_invitation
    from medical_vision_api.vision_knowledge import PROTOCOL, SCOPE_FIELDS

    client, stranger = ctx["a"], ctx["b"]
    identity = client.get("/api/auth/me").raise_for_status().json()
    stranger_identity = stranger.get("/api/auth/me").raise_for_status().json()
    assert {identity["role"], stranger_identity["role"]} == {"admin", "user"}
    owner, stranger_id = identity["id"], stranger_identity["id"]
    first, second, _ = ctx["runs"]
    first_root, second_root, stranger_root = [f"/api/research-runs/{r}" for r in ctx["runs"]]
    # The existing fixture generates private synthetic uploads. Substitute only the
    # sample identity lookup, so no actual image/model is needed for signed wire QA.
    eligible = True
    monkeypatch.setattr(followups, "sample_for_body", lambda scope: {"sample_id": "sample-2", "source_labels": []}
                        if eligible else None)
    if production:
        registered = followups.REGISTERED_SAMPLE_HASHES["sample-2"]
        monkeypatch.setattr(followups, "sample_catalog", lambda: [{
            "id": "sample-2", "input_sha256": registered[0], "sha256": registered[1],
        }])
        monkeypatch.setattr(followups, "approved_sample_bytes", lambda item: b"isolated sample fixture")
    closed = "能说说胸腔积液是怎么回事吗？"
    closed_second = "气胸这种术语指什么？"
    opened = "我需要知道气胸的症状"
    normalize = lambda value: unicodedata.normalize("NFKC", value)
    qwen_wire = {"question": normalize(closed), "evidence": [evidence_items([None] * 5)[2]]}
    qwen_second = {"question": normalize(closed_second), "evidence": [evidence_items([None] * 5)[3]]}
    qwen_symptom = {**qwen_second, "question": "想了解气胸的症状"}
    rag_wire = {"question": "想了解气胸的症状", "labels": ["E4"]}
    comparison = "胸腔积液和气胸在胸片上有何区别？"
    mechanism = "为什么气胸会让人气短？"
    symptoms_source = "这些症状的出处在哪？"
    compound = "可以按症状和气短原因分开讲讲气胸吗？"
    owner_compound = "气胸通常有什么表现，为什么可能气短？"
    other_compound = "气胸常见有哪些症状？气促的机制是什么？"
    partial_lesson = (
        "常见表现：这项原发性自发性气胸研究记录了胸痛、气短和咳嗽。 [来源1]\n\n"
        "气短原因：本轮获准资料没有解释气短的机制。"
    )
    location = "胸腔积液里的液体在身体的什么位置？"
    alternative_location = "胸膜腔积液的液体一般积在哪个部位？"
    generic_location = "胸腔积液时液体积在哪里？"
    location_source = "这段位置说明出自哪篇、哪一段？"
    location_source_synonym = "上轮关于位置的解剖说明来自哪篇文章、哪一段？"
    location_qwen = [{"question": normalize(question), "evidence": [evidence_items([None] * 5)[2]]}
                     for question in (location, alternative_location, generic_location)]
    location_rag = [{"question": wire["question"], "labels": ["E3"]} for wire in location_qwen]
    location_answer = "液体积在肺与胸壁之间的胸膜腔里。"
    location_references = {"references": ["K3"]}
    location_passage = "The pleural space is the narrow space between the lining of the lungs and of the chest wall."
    qwen_lesson_wires = (
        qwen_symptom, {**qwen_second, "question": normalize("气胸有哪些症状？")},
        *({**qwen_second, "question": normalize(question)} for question in (compound, owner_compound, other_compound)),
        {"question": normalize(comparison), "evidence": evidence_items([None] * 5)[2:4]},
        {**qwen_second, "question": normalize(mechanism)},
    )
    e2_variants = {
        "胸片上的心影增大，和心脏本身变大是一回事吗？": "胸片上的心影增大,和心脏本身变大是一回事吗?",
        "想请教一下，胸片上心影偏大就等于心脏真的变大吗？": "胸片上心影偏大就等于心脏真的变大吗?",
        "麻烦问一下，影像上心影扩大与心脏本身增大是同一概念吗？": "影像上心影扩大与心脏本身增大是同一概念吗?",
    }
    e2_definition = "胸片上的心影增大是什么意思？"
    e2_wires = [{"question": outbound, "evidence": [evidence_items([None] * 5)[1]]}
                for outbound in [*e2_variants.values(), normalize(e2_definition)]]
    e2_answer = {
        "kind": "education", "references": ["K2"],
        "text": "X 光胸片上显得大和心脏本身变大不能直接画等号。投照方式和呼吸相位会影响心胸比（CTR）的测量。[K2]",
    }
    lesson_output = {
        normalize(comparison): {"kind": "education", "references": ["K9"],
            "text": "在直立胸片上，胸腔积液可能表现为肋膈角变钝。气胸可显示脏层胸膜线，线外常缺乏肺纹理。"},
        normalize(mechanism): {"kind": "education", "references": ["K8"],
            "text": "气胸时，空气进入胸膜腔，可使肺扩张受限，因此可能出现气短。"},
        normalize(compound): {"kind": "education", "references": ["K7", "K8"],
            "text": "1. 常见症状 [K7]\n气胸可能伴有胸痛、咳嗽和气短，但不一定会胸痛。\n\n"
                    "2、气短的原因（K8）\n空气进入胸膜腔可使肺扩张受限，因此可能感到气短。"},
    }
    for variant in (owner_compound, other_compound):
        lesson_output[normalize(variant)] = dict(lesson_output[normalize(compound)])
    calls = []
    knowledge_scopes = []
    citations = {}
    transport_requests = []
    qwen_fails = False
    symptom_variant = "气胸的常见症状包括胸痛、气短及咳嗽。"

    def qwen(request):
        transport_requests.append(("qwen", request.method))
        messages = json.loads(request.content)["messages"]
        payload = json.loads(messages[1]["content"])
        assert payload in (qwen_wire, qwen_second, *qwen_lesson_wires, *e2_wires, *location_qwen)
        calls.append(("qwen", payload))
        if qwen_fails:
            return httpx.Response(503)
        output = {"kind": "education", "text": "胸腔积液是胸膜腔内液体积聚。", "references": ["K3"]}
        if payload == qwen_second:
            output = {"kind": "education", "text": "气胸是空气在胸膜腔内积聚。", "references": ["K4"]}
        if payload in location_qwen:
            assert "K3: 胸腔积液的液体积在胸膜腔" in messages[0]["content"]
            assert "K4:" not in messages[0]["content"]
            assert "出处由系统关联" in messages[0]["content"]
            output = {"kind": "education", "text": location_answer, **location_references}
        elif payload in e2_wires:
            assert "K2: 心胸比测量受呼吸相位和投照方式影响" in messages[0]["content"]
            assert "本轮资料允许的公开术语为：CT、CTR" in messages[0]["content"]
            output = e2_answer
        elif payload in (qwen_symptom, qwen_lesson_wires[1]):
            assert "事实" in messages[0]["content"]
            output = {"kind": "education", "references": ["K7"], "text": symptom_variant}
        elif payload["question"] in lesson_output:
            output = lesson_output[payload["question"]]
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(output)}}],
        })

    def knowledge(request):
        assert request.url.scheme == ("https" if production else "http")
        assert request.url.host == ("vision-knowledge.internal.test" if production else "127.0.0.1")
        transport_requests.append(("knowledge", request.method))
        scope = [request.headers[f"x-vision-{key}"] for key in SCOPE_FIELDS]
        assert owner not in scope and first not in scope and second not in scope
        fields = "\n".join((PROTOCOL, request.method, request.url.path, *scope,
                            request.headers["x-vision-time"], hashlib.sha256(request.content).hexdigest()))
        assert request.headers["x-vision-signature"] == hmac.digest(b"s" * 32, fields.encode(), "sha256").hex()
        if request.method == "GET":
            operation_id, _, citation_id = request.url.path.rsplit("/", 3)[1:]
            citation, passage, stored_scope = citations[operation_id]
            assert stored_scope == scope
            assert citation_id == citation["citation_id"]
            return httpx.Response(200, json=dict(citation, operation_id=operation_id, excerpt=passage))
        assert request.method == "POST"
        knowledge_scopes.append(scope)
        operation = json.loads(request.content)
        operation_id = operation.pop("operation_id")
        assert operation_id not in (owner, first, second)
        assert "parent_operation_id" not in operation
        location_turn = operation in location_rag
        if not location_turn:
            assert operation in (rag_wire, {"question": "气胸常见有哪些表现", "labels": ["E4"]},
                                 {"question": normalize(mechanism), "labels": ["E4"]},
                                 {"question": normalize(compound), "labels": ["E4"]},
                                 {"question": normalize(owner_compound), "labels": ["E4"]},
                                 {"question": "影像征象：" + normalize(comparison), "labels": ["E3", "E4"]})
        calls.append(("knowledge", operation))
        result = {
            "operation_id": operation_id, "parent_operation_id": None, "state": "complete",
            "retrieval_status": "no_hit", "retrieval_run_id": str(uuid.uuid4()), "retrieval_source": "milvus",
            "retrieval_executed": True, "provider_admissions": 0, "response": "合成资料未命中。", "citations": [],
        }
        if operation["question"] == normalize(compound):
            result["response"] = "获准资料没有同时支持常见症状和气短机制，缺少可核对的气短机制依据。"
        symptoms_match = operation["question"] == "气胸常见有哪些表现"
        partial_match = operation["question"] == normalize(owner_compound)
        if location_turn or symptoms_match or partial_match:
            formal = json.loads((Path(__file__).parent / "fixtures/vision-knowledge-v66-contract.json").read_bytes())
            source = dict(formal["response_examples"]["citation_get"])
            passage = source.pop("excerpt")
            source.pop("operation_id")
            source.pop("citation_id")
            source.update(label="E4", authors="合成作者", section="合成研究人群", edition="合成版次")
            if partial_match:
                source.update(title="合成气胸研究", section="Results", page_start=1, page_end=1)
                passage = "In this study of primary spontaneous pneumothorax, patients reported chest pain, dyspnea and cough."
            if location_turn:
                source.update(label="E3", title="合成胸膜解剖", section="胸膜腔", page_start=1, page_end=1)
                passage = location_passage
            source["excerpt_sha256"] = hashlib.sha256(passage.encode()).hexdigest()
            wire = json.dumps([operation_id, source], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
            source["citation_id"] = hashlib.sha256(wire).hexdigest()
            citations[operation_id] = (source, passage, scope)
            answer = "合成研究人群的公开资料描述。 [来源1]"
            if location_turn:
                answer = "液体积在肺与胸壁之间的胸膜腔。 [来源1]"
            elif partial_match:
                answer = partial_lesson
            result.update(retrieval_status="hit", provider_admissions=1, response=answer,
                          answer_sha256=hashlib.sha256(answer.encode()).hexdigest(), citations=[source])
        return httpx.Response(200, json=result)

    test_dir = tmp_path / "private"
    test_dir.mkdir(mode=0o700)

    def private_file(name, value):
        path = test_dir / name
        path.write_text(json.dumps(value))
        path.chmod(0o600)
        return path

    keys = private_file("knowledge.json", {"query": "fixture-token-isolated-for-tests",
        "actor_signing": (b"s"*32).hex(), "api_loopback": "http://127.0.0.1:53761"})
    scope_secret = test_dir / "scope-secret"
    scope_secret.write_text((b"t"*32).hex())
    scope_secret.chmod(0o600)
    qwen_env = test_dir / "qwen.env"
    qwen_env.write_text('export VISION_EXPLAINER_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"\n'
                        'VISION_EXPLAINER_MODEL=qwen3.8-flash\nVISION_EXPLAINER_API_KEY=fixture-only\n')
    qwen_env.chmod(0o600)
    private_file("legacy-owners.json", {"owners": []})
    revoked = private_file("revoked.json", {"owners": []})
    approval_config = {}
    if production:
        expires = int(datetime.now(UTC).timestamp()) + 3600
        approved = private_file("daily-approved.json", {"owners": {
            account: {"epoch": str(uuid.uuid4()), "expires_at": expires} for account in (owner, stranger_id)
        }})
        grants = private_file("daily-grants.json", {"schema": "vision-daily-grants-v1", "actors": {}})
        approval_config = {"knowledge_approved_owners_file": str(approved), "knowledge_daily_grants_file": str(grants)}
    config = private_file("invitation.json", {
        **approval_config,
        "qwen_env_file": str(qwen_env), "knowledge_client_file": str(keys), "scope_secret_file": str(scope_secret),
        "revoked_owners_file": str(revoked),
        **({"knowledge_base_url": "https://vision-knowledge.internal.test/"} if production else {}),
    })
    services = load_invitation(
        config, production=production,
        qwen_transport=httpx.MockTransport(qwen), knowledge_transport=httpx.MockTransport(knowledge),
    )
    ctx["app"].state.generation_services = stranger.app.state.generation_services = services

    def submit(path, question, mode, *, who=client, key=None, parent=None, reference=None, base="machine"):
        key = key or str(uuid.uuid4())
        result = who.post(path + "/followups", headers={"Idempotency-Key": key},
                          json={"base": base, "question": question, "mode": mode,
                                **({"parent_operation_id": parent} if parent else {}),
                                **({"reference": reference} if reference else {})})
        if result.status_code != 202:
            return result.status_code
        return next(row for row in who.get(path + "/record-followups").json()["items"] if row["operation_id"] == key)

    for root in (first_root, second_root):
        profile = client.get(root + "/followup-modes").json()
        assert profile["invited_learning"] and profile["modes"] == {"qwen": "isolated", "knowledge": "isolated"}
    assert stranger.get(first_root + "/followup-modes").status_code == 404
    assert client.get(stranger_root + "/followup-modes").status_code == 404
    assert stranger.get(stranger_root + "/followup-modes").json()["modes"] == {
        "qwen": "isolated", "knowledge": "isolated",
    }
    assert calls == []
    eligible = False
    assert client.get(first_root + "/followup-modes").json()["modes"]["qwen"] == "approval_required"
    assert submit(first_root, closed, "qwen").get("executed_mode") is None
    eligible = True
    assert submit(first_root, closed, "qwen", who=stranger) == 404
    assert submit(stranger_root, closed, "qwen", who=stranger)["executed_mode"] == "qwen"
    for question in ("我的报告上说气胸", "我最近胸痛是不是气胸？", "这张气胸多大？", "E4 的分数是多少？"):
        private = submit(first_root, question, "knowledge")
        assert private["status"] == "succeeded" and not private.get("executed_mode")
    assert calls == [("qwen", qwen_wire)]
    symptoms_closed = submit(first_root, opened, "qwen")
    assert symptoms_closed["answer"]["references"] == ["K7"] and symptoms_closed["executed_mode"] == "qwen"
    assert symptoms_closed["answer"]["text"] == symptom_variant
    symptom_variant = "换个角度说，气胸有时会让人胸口发疼、喘不上气，还可能咳嗽，但不一定会胸痛。"
    assert submit(first_root, opened, "qwen")["answer"]["text"] == symptom_variant
    combined = submit(first_root, compound, "qwen")
    assert combined["answer"]["references"] == ["K7", "K8"]
    assert combined["answer"]["text"] == lesson_output[normalize(compound)]["text"]

    on_topic = lesson_output[normalize(owner_compound)]
    on_topic["text"] = on_topic["text"].replace("胸痛、咳嗽和气短，但不一定会胸痛", "胸口疼痛，也可能气短")
    accepted = submit(first_root, owner_compound, "qwen")
    assert accepted["answer"]["text"] == on_topic["text"] and "local_fallback" not in accepted
    bad_number = "气胸造成气短的概率为50%。"
    on_topic["text"] = f"1. 常见症状 [K7]：可能有胸痛、咳嗽。\n2、原因 [K8]：肺扩张受限。{bad_number}"
    before = len(calls)
    operation = str(uuid.uuid4())
    fallback = submit(first_root, owner_compound, "qwen", key=operation)
    assert fallback["status"] == "succeeded" and fallback["executed_mode"] == "qwen"
    assert fallback["question"] == owner_compound
    assert fallback["local_fallback"] == {"error_code": "invalid_output", "rejection_detail": "teaching_numeric"}
    assert fallback["answer"]["references"] == ["K7", "K8"]
    assert "常见表现（K7）" in fallback["answer"]["text"] and "为什么可能气短（K8）" in fallback["answer"]["text"]
    assert bad_number not in fallback["answer"]["text"]
    assert submit(first_root, owner_compound, "qwen", key=operation)["id"] == fallback["id"]
    assert len(calls) == before + 1 and calls[-1] == ("qwen", {**qwen_second, "question": normalize(owner_compound)})
    for ref, quote in (("K7", "Chest pain, shortness of breath"), ("K8", "put pressure on the lung")):
        path = f"{first_root}/followups/{fallback['id']}/knowledge/{ref}"
        assert quote in client.get(path).raise_for_status().json()["snapshot"]["entry"]["excerpt"]["text"]
        assert stranger.get(path).status_code == 404

    for refs, reason in ((["K8"], "teaching_references"), (["K7", "K8"], "teaching_facts")):
        lesson_output[normalize(other_compound)] = {
            "kind": "education", "references": refs,
            "text": "胸膜腔内积气会使肺扩张受限，因此可能感到气促。",
        }
        partial = submit(first_root, other_compound, "qwen")
        assert partial["local_fallback"]["rejection_detail"] == reason
        assert partial["answer"]["references"] == ["K7", "K8"]

    from medical_vision_api.teaching_answer import (
        LESSONS,
        PNEUMOTHORAX_MECHANISM,
        PNEUMOTHORAX_SYMPTOMS,
    )

    for topic, available in ((PNEUMOTHORAX_SYMPTOMS, "K8"), (PNEUMOTHORAX_MECHANISM, "K7")):
        with monkeypatch.context() as missing:
            missing.delitem(LESSONS, topic)
            failed_compound = submit(first_root, owner_compound, "qwen")
            assert failed_compound["error_code"] == "invalid_output" and failed_compound["answer"] is None
            assert "local_fallback" not in failed_compound
            local_partial = submit(first_root, owner_compound, "local")
            assert local_partial["answer"]["references"] == [available]
            assert "本机暂无可核对的对应出处" in local_partial["answer"]["text"]
    before = calls[:]
    local_compound = submit(first_root, owner_compound, "local")
    assert local_compound["id"] != failed_compound["id"] and local_compound["answer"]["references"] == ["K7", "K8"]
    assert not local_compound.get("executed_mode") and "local_fallback" not in local_compound
    history = client.get(first_root + "/record-followups").json()["items"]
    assert next(row for row in history if row["id"] == failed_compound["id"]) == failed_compound
    for question, ref in (("气胸有哪些症状？", "K7"), (mechanism, "K8")):
        assert submit(first_root, question, "local")["answer"]["references"] == [ref]
    for detail in ("我的胸片也是这样吗？", "我今天胸痛？"):
        case = submit(first_root, owner_compound + detail, "qwen")
        assert not case.get("executed_mode") and "local_fallback" not in case
    assert calls == before
    before_private = calls[:]
    mixed = submit(first_root, compound + " 病历号PX-2033，陈明", "qwen")
    assert not mixed.get("executed_mode") and calls == before_private
    recalled = submit(first_root, symptoms_source, "qwen")
    assert not recalled.get("executed_mode") and recalled["answer"]["references"] == ["K7"]
    key = str(uuid.uuid4())
    turn = submit(first_root, closed, "qwen", key=key)
    assert turn["question"] == closed and turn["executed_mode"] == "qwen" and turn["generation_origin"] == "isolated"
    assert submit(first_root, closed, "qwen", key=key)["id"] == turn["id"]
    assert submit(second_root, closed_second, "qwen")["executed_mode"] == "qwen"
    first_rag = submit(first_root, opened, "knowledge", key=owner)
    assert first_rag["operation_id"] == owner
    before_replay = calls[:]
    assert submit(first_root, opened, "knowledge", key=owner)["id"] == first_rag["id"]
    assert calls == before_replay
    second_rag = submit(second_root, "气胸常见有哪些表现", "knowledge")
    assert first_rag["executed_mode"] == "knowledge" and first_rag["answer"]["zero_hits"]
    assert first_rag["answer"]["references"] == ["K7"]
    assert "知识库未找到本轮的症状资料" in first_rag["answer"]["text"]
    assert "胸痛、气短和咳嗽" in first_rag["answer"]["text"]
    no_hit_source = f"{first_root}/followups/{first_rag['id']}/knowledge/K7"
    assert client.get(no_hit_source).json()["snapshot"]["reference"] == "K7"
    assert second_rag["executed_mode"] == "knowledge" and not second_rag["answer"]["zero_hits"]
    citation = second_rag["answer"]["literature"][0]
    assert citation["authors"] == "合成作者" and citation["version"] == "合成版次"
    assert "合成研究人群" in citation["location"]
    assert "K7" not in second_rag["answer"]["references"]
    citation_path = f"{second_root}/followups/{second_rag['id']}/literature/{citation['id']}"
    citation_params = {"base": "machine", "body_key": second_rag["body_key"]}
    assert client.get(citation_path, params=citation_params).json()["citation"]["excerpt"]
    assert stranger.get(citation_path, params=citation_params).status_code == 404
    signs = "一般在胸片上有哪些典型征象？"
    auto_source = submit(second_root, symptoms_source, "knowledge")
    assert auto_source["knowledge_source"] == "milvus" and auto_source["previous_source_turn"] == second_rag["id"]
    unrelated_source = submit(first_root, symptoms_source, "knowledge")
    assert unrelated_source["answer"]["zero_hits"] and unrelated_source["previous_source_turn"] == first_rag["id"]
    assert submit(first_root, signs, "knowledge", parent=second_rag["operation_id"]) == 422
    private_image = submit(second_root, "这张胸片上有没有气胸的典型征象？", "knowledge")
    assert not private_image.get("executed_mode")
    assert knowledge_scopes[1] == knowledge_scopes[2]
    assert knowledge_scopes[0][0] == knowledge_scopes[1][0]
    assert knowledge_scopes[0][1:] != knowledge_scopes[1][1:]
    for question, ref in ((comparison, "K9"), (mechanism, "K8")):
        canonical = normalize(question)
        turn = submit(stranger_root, question, "qwen", who=stranger)
        assert turn["question"] == question and turn["answer"]["text"] == lesson_output[canonical]["text"]
        assert turn["answer"]["references"] == [ref] and turn["executed_mode"] == "qwen"
    compared = submit(stranger_root, comparison, "knowledge", who=stranger)
    assert compared["answer"]["zero_hits"]
    causal = submit(stranger_root, mechanism, "knowledge", who=stranger)
    assert causal["answer"]["zero_hits"] and "为什么" in causal["answer"]["text"]
    assert "咳嗽" not in causal["answer"]["text"]
    combined_rag = submit(stranger_root, compound, "knowledge", who=stranger)
    assert combined_rag["answer"]["zero_hits"] and combined_rag["executed_mode"] == "knowledge"
    assert combined_rag["answer"]["text"] == "获准资料没有同时支持常见症状和气短机制，缺少可核对的气短机制依据。"
    assert combined_rag["answer"]["references"] == [] and not combined_rag["answer"]["literature"]
    with ctx["engine"].connect() as conn:
        receipt = conn.execute(text("""
            SELECT generation->'receipt' FROM vision_followup_turns WHERE id=:id
        """), {"id": combined_rag["id"]}).scalar_one()
    assert receipt["provider_admissions"] == 0 and receipt["retrieval_status"] == "no_hit"
    assert ("knowledge", {"question": normalize(compound), "labels": ["E4"]}) in calls
    partial_rag = submit(stranger_root, owner_compound, "knowledge", who=stranger)
    assert partial_rag["question"] == owner_compound and partial_rag["answer"]["text"] == partial_lesson
    assert not partial_rag["answer"]["zero_hits"] and partial_rag["answer"]["literature"]
    assert partial_rag["executed_mode"] == "knowledge" and partial_rag["knowledge_source"] == "milvus"
    citation, = partial_rag["answer"]["literature"]
    assert citation["title"] == "合成气胸研究" and citation["location"] == "第 1 页 · Results"
    params = {"base": "machine", "body_key": partial_rag["body_key"]}
    first_path = f"{stranger_root}/followups/{partial_rag['id']}/literature/{citation['id']}"
    first_excerpt = stranger.get(first_path, params=params).raise_for_status().json()["citation"]["excerpt"]
    assert "chest pain, dyspnea and cough" in first_excerpt
    assert client.get(first_path, params=params).status_code == 404
    source_rag = submit(stranger_root, symptoms_source, "knowledge", who=stranger)
    assert source_rag["previous_source_turn"] == partial_rag["id"] and source_rag["knowledge_source"] == "milvus"
    next_citation, = source_rag["answer"]["literature"]
    assert next_citation["id"] != citation["id"] and next_citation["location"] == citation["location"]
    next_path = f"{stranger_root}/followups/{source_rag['id']}/literature/{next_citation['id']}"
    assert stranger.get(next_path, params=params).raise_for_status().json()["citation"]["excerpt"] == first_excerpt
    assert stranger.get(next_path.replace(next_citation["id"], citation["id"]), params=params).status_code == 404
    assert client.get(next_path, params=params).status_code == 404

    # A named E3 anatomy question starts a fresh topic, even after an E4 result
    # and with an earlier E4 UI selection or an explicitly attached E4 parent.
    assert submit(first_root, location, "qwen", reference="E4")["answer"]["text"] == location_answer
    anatomy = submit(stranger_root, location, "qwen", who=stranger, reference="E4")
    assert anatomy["executed_mode"] == "qwen" and anatomy["answer"]["references"] == ["K3"]
    assert anatomy["answer"]["text"] == location_answer and calls[-1] == ("qwen", location_qwen[0])
    path = f"{stranger_root}/followups/{anatomy['id']}/knowledge/K3"
    frozen = stranger.get(path).raise_for_status().json()["snapshot"]
    assert "覆盖肺的外表面，也衬在胸腔内壁" in frozen["entry"]["excerpt"]["text"]
    assert client.get(path).status_code == 404
    recalled_anatomy = submit(stranger_root, location_source, "qwen", who=stranger)
    assert recalled_anatomy["answer"]["knowledge_refs"] == [frozen] and not recalled_anatomy.get("executed_mode")

    for mode in ("qwen", "knowledge"):
        before_side = transport_requests[:]
        posture = submit(stranger_root, "胸腔积液和气胸在左侧卧位的胸片征象有何区别？", mode, who=stranger)
        assert posture["answer"]["references"] == ["K9"] and "征象受投照体位" in posture["answer"]["text"]
        assert not posture.get("executed_mode")
        personal = submit(stranger_root, "我今天胸痛，这张片的积液在右侧吗？", mode, who=stranger, reference="E3")
        assert "无法判断个人症状的原因" in personal["answer"]["text"]
        assert personal["answer"]["references"] == [] and not personal.get("executed_mode")
        case = submit(stranger_root, "这张片的积液在哪一侧？", mode, who=stranger, reference="E3")
        assert NO_EFFUSION_SIDE in case["answer"]["text"] and case["answer"]["references"] == ["E3"]
        assert not case.get("requested_mode") and not case.get("executed_mode") and not case.get("generation_origin")
        assert transport_requests == before_side

        teaching = submit(stranger_root, generic_location, mode, who=stranger, reference="E4")
        assert teaching["executed_mode"] == mode and teaching["generation_origin"] == "isolated"
        assert "液体积在肺与胸壁之间的胸膜腔" in teaching["answer"]["text"]
        if mode == "knowledge":
            reference, = teaching["answer"]["literature"]
            original_path = f"{stranger_root}/followups/{teaching['id']}/literature/{reference['id']}"
            original_query = {"base": "machine", "body_key": teaching["body_key"]}
            assert stranger.get(original_path, params=original_query).raise_for_status().json()["citation"]["excerpt"] == location_passage
        else:
            assert teaching["answer"]["references"] == ["K3"] and teaching["answer"]["knowledge_refs"] == [frozen]
        assert calls[-1] == (mode, location_rag[-1] if mode == "knowledge" else location_qwen[-1])

        before_side = transport_requests[:]
        terse = submit(stranger_root, "哪边？", mode, who=stranger, reference="E3",
                       )
        assert NO_EFFUSION_SIDE in terse["answer"]["text"] and terse["answer"]["references"] == ["E3"]
        assert not terse.get("requested_mode") and not terse.get("executed_mode") and not terse.get("generation_origin")
        assert transport_requests == before_side

    location_answer = "液体积在胸膜腔，也就是两层胸膜之间的间隙，不积在肺里。"
    assert submit(stranger_root, alternative_location, "qwen", who=stranger)["answer"]["text"] == location_answer
    for location_references, suffix in (
        ({"references": []}, ""),
        ({}, ""),
        ({"references": None}, ""),
        ({"references": [" 【Ｋ３】 "]}, "〔ｋ３〕"),
        ({"references": "(K 3)"}, "（K 3）"),
    ):
        location_answer = "胸腔积液是在肺和胸壁之间的胸膜腔里。" + suffix
        before = len(calls)
        operation = str(uuid.uuid4())
        accepted = submit(stranger_root, location, "qwen", who=stranger, key=operation)
        assert accepted["executed_mode"] == "qwen" and "local_fallback" not in accepted
        assert accepted["answer"]["text"] == location_answer
        assert accepted["answer"]["references"] == ["K3"] and accepted["answer"]["knowledge_refs"] == [frozen]
        assert submit(stranger_root, location, "qwen", who=stranger, key=operation)["id"] == accepted["id"]
        assert len(calls) == before + 1
    location_answer = "液体积在肺与胸壁之间的胸膜腔里。"
    for location_references in ({"references": ["K8"]}, {"references": ["K3", "K8"]}, {"references": "其他来源"}):
        rejected = submit(stranger_root, location, "qwen", who=stranger)
        assert rejected["error_code"] == "invalid_output" and rejected["answer"] is None
    location_references = {}
    for invalid_location in (
        "胸腔积液的液体在肺内部。[K3]",
        "液体积在胸膜腔，即肺与胸壁之间，但液体在肺内。[K3]",
        "液体积在胸膜腔，即肺与胸壁之间。你这张图液体在右侧。[K3]",
        "液体积在胸膜腔，即肺与胸壁之间。〔Ｋ ８〕",
        "液体积在胸膜腔，即肺与胸壁之间。出处为某医院。",
        "液体积在胸膜腔，即肺与胸壁之间。https://example.test/",
        None,
    ):
        location_answer = invalid_location
        rejected = submit(stranger_root, location, "qwen", who=stranger)
        assert rejected["error_code"] == "invalid_output" and rejected["answer"] is None

    anonymous_local = submit(stranger_root, location, "local", who=stranger)
    assert anonymous_local["answer"]["references"] == ["K3"] and not anonymous_local.get("executed_mode")
    before_private = list(calls)
    for mode in ("qwen", "knowledge"):
        for unsafe in ("这张胸片上的胸腔积液在什么位置？", "我身体里的胸腔积液在哪儿？"):
            local_answer = submit(stranger_root, unsafe, mode, who=stranger)
            assert not local_answer.get("executed_mode") and "不能据标签或分数推断" in local_answer["answer"]["text"]
    assert calls == before_private

    foreign_parent = second_rag["operation_id"]
    old_parent = partial_rag["operation_id"]
    assert submit(stranger_root, location, "knowledge", parent=foreign_parent, who=stranger) == 422
    assert submit(first_root, location, "knowledge", parent=foreign_parent) == 422
    revision = stranger.post(stranger_root + "/revisions", headers={"Idempotency-Key": str(uuid.uuid4())}, json={
        "base_revision_id": None,
        "source_digest": stranger.get(stranger_root + "/revision-head").json()["source_digest"],
        "items": {f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)},
        "note": "新正文",
    }).raise_for_status().json()["revision"]["id"]
    assert submit(stranger_root, location, "knowledge", parent=old_parent, who=stranger, base=revision) == 422
    assert calls == before_private

    anatomy_rag = submit(stranger_root, location, "knowledge", who=stranger, reference="E4")
    assert anatomy_rag["executed_mode"] == "knowledge" and anatomy_rag["knowledge_source"] == "milvus"
    assert calls[-1] == ("knowledge", location_rag[0])
    assert "肺与胸壁之间的胸膜腔" in anatomy_rag["answer"]["text"]
    natural_rag = submit(stranger_root, alternative_location, "knowledge", who=stranger)
    assert natural_rag["knowledge_source"] == "milvus" and calls[-1] == ("knowledge", location_rag[1])
    continuation = submit(stranger_root, location_source, "knowledge", who=stranger)
    assert continuation["knowledge_source"] == "milvus" and calls[-1][1] == location_rag[1]
    natural_source = submit(stranger_root, location_source_synonym, "knowledge", who=stranger)
    assert natural_source["knowledge_source"] == "milvus" and calls[-1][1] == location_rag[1]
    before_unapproved_source = list(calls)
    for question in (
        "这段位置说明出自哪篇、哪一段？附病历号ABC",
        "原资料出自哪篇？",
        "我的胸片出处在哪？",
        "这段位置说明出自哪篇、哪一段？甲乙丙",
    ):
        blocked_source = submit(stranger_root, question, "knowledge", who=stranger)
        assert not blocked_source.get("executed_mode")
    assert submit(first_root, location_source, "knowledge", parent=natural_rag["operation_id"]) == 422
    assert calls == before_unapproved_source
    for turn in (anatomy_rag, natural_rag, continuation, natural_source):
        citation, = turn["answer"]["literature"]
        path = f"{stranger_root}/followups/{turn['id']}/literature/{citation['id']}"
        assert stranger.get(path, params=params).raise_for_status().json()["citation"]["excerpt"] == location_passage
        assert client.get(path, params=params).status_code == 404
    for symptom_variant, reason in (
        ("你这张胸片有气胸。", "teaching_individual"),
        ("气短应当立即用药。", "teaching_advice"),
        ("1. 常见症状：气胸出现气短的概率为50%。", "teaching_numeric"),
        ("PTX 可能会引起气短。", "teaching_ascii_format"),
    ):
        invalid = submit(first_root, "气胸有哪些症状？", "qwen")
        assert invalid["error_code"] == "invalid_output" and invalid["answer"] is None
        with ctx["engine"].connect() as conn:
            rejected = conn.execute(text("""
                SELECT generation->>'rejection_detail', answer FROM vision_followup_turns WHERE id=:id
            """), {"id": invalid["id"]}).one()
            assert tuple(rejected) == (reason, None)
    for question, outbound in e2_variants.items():
        turn = submit(second_root, question, "qwen")
        assert turn["question"] == question and turn["answer"]["text"] == e2_answer["text"]
        assert turn["executed_mode"] == "qwen" and turn["answer"]["references"] == ["K2"]
        assert "local_fallback" not in turn
        assert calls[-1] == ("qwen", {"question": outbound, "evidence": [evidence_items([None] * 5)[1]]})
        source_path = f"{second_root}/followups/{turn['id']}/knowledge/K2"
        source = client.get(source_path).raise_for_status().json()["snapshot"]["entry"]
        assert "respiratory phase and radiographic projection" in source["excerpt"]["text"]
    e2_question = next(iter(e2_variants))
    bad_prose = "胸腔积液是空气积聚。"
    e2_answer["text"] = bad_prose
    before_fallback = len(calls)
    operation = str(uuid.uuid4())
    recovered = submit(second_root, e2_question, "qwen", key=operation)
    assert recovered["status"] == "succeeded" and recovered["operation_id"] == operation
    assert recovered["question"] == e2_question and recovered["executed_mode"] == "qwen"
    assert recovered["generation_origin"] == "isolated" and recovered["requested_mode"] == "qwen"
    assert recovered["local_fallback"] == {"error_code": "invalid_output", "rejection_detail": "teaching_facts"}
    assert recovered["answer"]["references"] == ["K2"] and "无法确认心脏本身变大" in recovered["answer"]["text"]
    assert bad_prose not in recovered["answer"]["text"]
    assert submit(second_root, e2_question, "qwen", key=operation)["id"] == recovered["id"]
    assert len(calls) == before_fallback + 1
    with ctx["engine"].connect() as conn:
        persisted = conn.execute(text("""
            SELECT owner_id::text, run_id::text, body_key, operation_id::text, status, generation, answer
            FROM vision_followup_turns WHERE id=:id
        """), {"id": recovered["id"]}).mappings().one()
        assert persisted["owner_id"] == owner and persisted["run_id"] == second
        assert persisted["body_key"] == recovered["body_key"] and persisted["operation_id"] == operation
        assert persisted["status"] == "succeeded"
        assert persisted["generation"]["rejection_detail"] == "teaching_facts"
        assert persisted["generation"]["local_fallback"] == recovered["local_fallback"]
        assert bad_prose not in json.dumps(dict(persisted), ensure_ascii=False)
    fallback_source = f"{second_root}/followups/{recovered['id']}/knowledge/K2"
    assert client.get(fallback_source).json()["snapshot"]["reference"] == "K2"
    assert stranger.get(fallback_source).status_code == 404

    different = submit(second_root, e2_definition, "qwen")
    assert different["status"] == "failed" and different["error_code"] == "invalid_output"
    assert different["answer"] is None and "local_fallback" not in different
    before_missing = len(calls)
    with monkeypatch.context() as missing:
        missing.setattr(research_generation, "public_sources", lambda *_: {})
        insufficient = submit(second_root, e2_question, "qwen")
    assert insufficient["error_code"] == "no_evidence" and insufficient["answer"] is None
    assert "local_fallback" not in insufficient and len(calls) == before_missing

    before_local = calls[:]
    question = "想请教一下，胸片上心影偏大就等于心脏真的变大吗？这是我自己的胸片。"
    private_e2 = submit(second_root, question, "qwen")
    assert private_e2["question"] == question and not private_e2.get("executed_mode")
    assert "local_fallback" not in private_e2
    assert "涉及个人情况、当前影像或私有资料" in private_e2["answer"]["text"]
    unknown_e2 = submit(second_root, "想请教一下，心影增大与陌生编号的征象是一回事吗？", "qwen")
    assert not unknown_e2.get("executed_mode") and "当前问题无法使用所选服务" in unknown_e2["answer"]["text"]
    assert calls == before_local
    qwen_fails = True
    failed = submit(second_root, closed_second, "qwen")
    assert failed["error_code"] == "provider_error" and failed["answer"] is None and failed["executed_mode"] == "qwen"
    original_generation = followups.generated_followup

    def revoke_before_dispatch(*args):
        private_file("revoked.json", {"owners": [stranger_id]})
        return original_generation(*args)

    before_revocation = calls[:]
    with monkeypatch.context() as revoke:
        revoke.setattr(followups, "generated_followup", revoke_before_dispatch)
        blocked = submit(stranger_root, mechanism, "qwen", who=stranger)
    assert blocked["error_code"] == "source_changed" and not blocked.get("executed_mode")
    assert calls == before_revocation
    assert stranger.get(stranger_root + "/followup-modes").json()["modes"]["qwen"] == "approval_required"
    assert submit(stranger_root, mechanism, "qwen", who=stranger) == 403
    assert stranger.get("/api/auth/me").status_code == 200
    private_file("revoked.json", {"owners": []})
    original_dispatch = followups.vision_knowledge.dispatch

    def revoke_before_knowledge_dispatch(*args):
        private_file("revoked.json", {"owners": [stranger_id]})
        return original_dispatch(*args)

    with monkeypatch.context() as revoke:
        revoke.setattr(followups.vision_knowledge, "dispatch", revoke_before_knowledge_dispatch)
        rejected_knowledge = submit(stranger_root, opened, "knowledge", who=stranger)
    assert rejected_knowledge["error_code"] == "source_changed" and not rejected_knowledge.get("executed_mode")
    assert calls == before_revocation
    assert stranger.get(first_path, params=params).status_code == 403
    private_file("revoked.json", {"owners": [owner, stranger_id]})
    assert client.get(first_root + "/followup-modes").json()["modes"]["knowledge"] == "approval_required"
    assert submit(first_root, closed, "qwen") == 403
    assert client.get(citation_path, params=citation_params).status_code == 403
    assert submit(first_root, opened, "local")["answer"]["references"] == ["K7"]
    assert ("knowledge", {"question": "影像征象：" + normalize(comparison), "labels": ["E3", "E4"]}) in calls
    assert ("knowledge", {"question": normalize(mechanism), "labels": ["E4"]}) in calls


def test_image_chat_uses_current_score_and_two_independent_signed_queries(ctx, monkeypatch):
    import hmac

    from medical_vision_api import followups
    from medical_vision_api.e3_pilot_transport import QueryKeys
    from medical_vision_api.explainer import ExplainerConfig
    from medical_vision_api.invited_learning import InvitedAccess
    from medical_vision_api.research_generation import GenerationServices, QwenAdapter
    from medical_vision_api.vision_knowledge import (
        PREFIX,
        PROTOCOL,
        SCOPE_FIELDS,
        KnowledgeClient,
    )

    monkeypatch.setattr(followups, "sample_for_body", lambda _: {"sample_id": "fixture", "source_labels": []})
    score = 0.3687
    original_context = followups.context

    def score_context(*args):
        result = original_context(*args)
        result["evidence"] = [
            {**item, "score": score} if item["reference"] == "E3" else item
            for item in result["evidence"]
        ]
        return result

    monkeypatch.setattr(followups, "context", score_context)
    calls = []

    def qwen(request):
        payload = json.loads(json.loads(request.content)["messages"][1]["content"])
        assert payload == {"question": "本图 E3 的模型分数是多少？", "evidence": [
            {"reference": "E3", "label": "积液", "score": score},
        ]}
        calls.append(("qwen", request.method, None))
        output = {"kind": "scores", "references": ["E3"], "literature": [],
                  "text": f"E3 的模型分数为 {score:.4f}。"}
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(output)}}],
        })

    citation_fixtures = {}

    def knowledge(request):
        scope = [request.headers[f"x-vision-{field}"] for field in SCOPE_FIELDS]
        signed = "\n".join((PROTOCOL, request.method, request.url.path, *scope,
            request.headers["x-vision-time"], hashlib.sha256(request.content).hexdigest()))
        assert request.headers["x-vision-signature"] == hmac.digest(b"s" * 32, signed.encode(), "sha256").hex()
        if request.method == "GET":
            operation, citation_id = request.url.path.removeprefix(PREFIX + "/operations/").split("/citations/")
            citation, excerpt = citation_fixtures[operation]
            assert citation_id == citation["citation_id"]
            calls.append(("knowledge", request.method, operation))
            return httpx.Response(200, json={**citation, "operation_id": operation, "excerpt": excerpt})
        assert request.url.path == PREFIX + "/queries"
        payload = json.loads(request.content)
        assert set(payload) == {"operation_id", "question", "labels"}
        assert payload["labels"] == ["E3"]
        assert payload["question"].rstrip("?？") == "胸腔积液是什么意思"
        operation = payload["operation_id"]
        index = len(calls)
        calls.append(("knowledge", request.method, operation))
        excerpt = f"资料 {index} 说明胸腔积液是胸膜腔内液体积聚。"
        source = {
            "title": f"合成资料 {index}", "edition": "r1", "filename": f"source-{index}.pdf",
            "section": "术语", "label": "K3", "source_url": "https://example.org/terms",
            "page_start": index, "page_end": index, "chunk_index": index,
            "source_generation": str(uuid.UUID(int=index)), "source_revision": 1,
            "excerpt_sha256": hashlib.sha256(excerpt.encode()).hexdigest(),
            "authors": None, "license_url": None, "upstream_version": None,
        }
        canonical = json.dumps([operation, source], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        citation = {**source, "citation_id": hashlib.sha256(canonical.encode()).hexdigest()}
        citation_fixtures[operation] = citation, excerpt
        answer = "胸腔积液是胸膜腔内液体积聚。[来源1]"
        return httpx.Response(200, json={
            "operation_id": operation, "parent_operation_id": None, "state": "complete",
            "retrieval_status": "hit", "retrieval_run_id": str(uuid.uuid4()), "retrieval_executed": True,
            "retrieval_source": "milvus", "provider_admissions": 1, "response": answer,
            "citations": [citation], "answer_sha256": hashlib.sha256(answer.encode()).hexdigest(),
        })

    ctx["app"].state.generation_services = GenerationServices(
        InvitedAccess(None), five_label_followups=True, private_learning_only=True,
        qwen=QwenAdapter(ExplainerConfig("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-test", "fixture"),
                         transport=httpx.MockTransport(qwen)),
        vision_knowledge=KnowledgeClient(QueryKeys("a"*32, b"s"*32, b"k"*32, frozenset(), 56503),
                                         httpx.MockTransport(knowledge)),
    )
    root = f"/api/research-runs/{ctx['runs'][0]}"
    client = ctx["a"]
    for index, question in enumerate(("这张图的 E3 分数和来源是什么？", "那它是什么意思？", "刚才这段出自哪里？")):
        response = client.post(root + "/followups", json={"base": "machine", "question": question,
                               "mode": "qwen" if index == 0 else "knowledge"},
                               headers={"Idempotency-Key": str(uuid.uuid4())})
        assert response.status_code == 202, response.text
    turns = client.get(root + "/followups").raise_for_status().json()["items"]
    assert [turn["status"] for turn in turns] == ["succeeded"] * 3
    assert f"{score:.4f}" in turns[0]["answer"]["text"]
    assert turns[2]["previous_source_turn"] == turns[1]["id"]
    assert [entry[:2] for entry in calls] == [("qwen", "POST"), ("knowledge", "POST"), ("knowledge", "POST")]
    assert calls[1][2] != calls[2][2]
    before_conflict = calls[:]
    response = client.post(root + "/followups", json={"base": "machine",
                           "question": "这些症状的出处在哪？", "mode": "knowledge"},
                           headers={"Idempotency-Key": str(uuid.uuid4())})
    assert response.status_code == 202
    ambiguous = client.get(root + "/followups").json()["items"][-1]
    assert not ambiguous.get("executed_mode")
    assert "请说明你想问的术语" in ambiguous["answer"]["text"] and not ambiguous["answer"]["references"]
    assert calls == before_conflict
    for index, turn in enumerate(turns[1:], 1):
        citation = turn["answer"]["literature"][0]
        assert citation["title"] == f"合成资料 {index}"
        result = client.get(f"{root}/followups/{turn['id']}/literature/{citation['id']}",
                            params={"base": "machine", "body_key": client.get(root + "/followups").json()["body_key"]})
        assert result.status_code == 200, result.text
        assert result.json()["citation"]["excerpt"] == citation_fixtures[calls[index][2]][1]
    assert [item[1] for item in calls] == ["POST", "POST", "POST", "GET", "GET"]
    # A durable old receipt can be read by its ID while the composer sends a new question.
    old_operation = turns[1]["operation_id"]
    with ctx["engine"].begin() as connection:
        connection.execute(text("""
            UPDATE vision_followup_turns
            SET status='pending', answer=NULL, finished_at=NULL,
                generation=jsonb_set(generation, '{vision_knowledge,receipt_accepted}', 'true'::jsonb)
            WHERE id=:id
        """), {"id": turns[1]["id"]})
    old = next(turn for turn in client.get(root + "/followups").json()["items"]
               if turn["operation_id"] == old_operation)
    assert old["status"] == "awaiting_receipt"
    new_operation = str(uuid.uuid4())
    response = client.post(root + "/followups", json={"base": "machine", "mode": "knowledge",
                           "question": "胸腔积液是什么意思？"}, headers={"Idempotency-Key": new_operation})
    assert response.status_code == 202
    new = client.get(root + "/followups").json()["items"][-1]
    assert new["status"] == "succeeded" and new["operation_id"] == new_operation
    assert calls[-1][:2] == ("knowledge", "POST") and calls[-1][2] not in (calls[1][2], calls[2][2])
