"""Knowledge question upgrade, owner scoping, frozen sources and summaries on disposable PG."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

from fastapi.testclient import TestClient
from sqlalchemy import text
from test_records_v17 import ORIGIN, context, key, login, report  # noqa: F401
from test_records_v21 import library_entry

from medical_vision_api import knowledge_questions
from medical_vision_api.knowledge_library import register
from medical_vision_api.manage import apply_migrations

ROOT = Path(__file__).resolve().parents[3]
SESSIONS = "/api/knowledge-questions/conversations"


def test_upgrade_and_personal_knowledge_question_lifecycle(
    context,  # noqa: F811
    monkeypatch,
    tmp_path,
):
    a, accounts, app, engine = context
    b = TestClient(app, headers=ORIGIN)
    login(b, accounts["b"])
    current_a = accounts["a"]["runs"][4]
    second_a = accounts["a"]["runs"][6]
    original_a = accounts["a"]["runs"][0]
    before_revision = accounts["a"]["revisions"][0]
    earlier = report(a, f"/api/research-runs/{original_a}", before_revision)
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    migration = "022_knowledge_questions.sql"
    (migrations / migration).symlink_to(ROOT / "apps/api/migrations" / migration)
    with engine.begin() as conn:
        relation = text("SELECT to_regclass('vision_knowledge_turns') IS NOT NULL")
        baseline = conn.execute(
            text("SELECT max(version) FROM vision_schema_version")
        ).scalar_one()
        if baseline == 21:
            assert conn.execute(relation).scalar_one() is False
            probe = conn.begin_nested()
            apply_migrations(conn, migrations)
            assert conn.execute(relation).scalar_one() is True
            probe.rollback()
            assert conn.execute(relation).scalar_one() is False
        apply_migrations(conn, migrations)
        apply_migrations(conn, migrations)
        assert (
            conn.execute(
                text("SELECT max(version) FROM vision_schema_version")
            ).scalar_one()
            == 22
        )

    def study(run):
        return f"/api/research-runs/{run}"

    def start(client, item, **scope):
        result = client.post(
            SESSIONS,
            json={
                "knowledge_id": item["knowledge_id"],
                "version": item["version"],
                **scope,
            },
        )
        assert result.status_code == 200, result.text
        return SESSIONS + "/" + result.json()["id"]

    def asking(client, root, question, operation=None, run=None):
        return client.post(
            root + "/turns",
            json={"question": question},
            headers=operation or key(),
            params={"run_id": run} if run else {},
        )

    def showing(client, root, run=None):
        value = client.get(root, params={"run_id": run} if run else {})
        assert value.status_code == 200, value.text
        return value.json()

    def ask(client, root, question, run=None):
        result = asking(client, root, question, run=run)
        assert result.status_code == 202, result.text
        return next(
            x
            for x in showing(client, root, run)["turns"]
            if x["id"] == result.json()["id"]
        )

    concepts = a.get("/api/knowledge-questions/concepts").json()["items"]
    assert [entry["knowledge_id"] for entry in concepts] == [
        "K1",
        "K2",
        "K3",
        "K4",
        "K5",
    ]
    lungs, chest = concepts[0], concepts[3]
    owned_body = a.get(study(current_a) + "/followups").json()["body_key"]
    direct = a.get(study(current_a) + "/knowledge/E4").json()
    drawer_request = {
        "knowledge_id": "E4",
        "version": direct["display_sha256"],
        "run_id": current_a,
        "body_key": owned_body,
    }
    drawer = start(a, drawer_request, run_id=current_a, body_key=owned_body)
    assert start(a, drawer_request, run_id=current_a, body_key=owned_body) == drawer
    assert b.post(SESSIONS, json=drawer_request).status_code == 404
    assert (
        a.post(SESSIONS, json={**drawer_request, "body_key": "stale"}).status_code
        == 409
    )
    assert (
        a.post(SESSIONS, json={**drawer_request, "version": "a" * 64}).status_code
        == 409
    )
    assert a.get(drawer).status_code == 404
    assert a.get(drawer, params={"run_id": second_a}).status_code == 404
    assert b.get(drawer, params={"run_id": current_a}).status_code == 404
    assert asking(a, drawer, "气胸是什么意思？", run=second_a).status_code == 404
    assert ask(a, drawer, "气胸是什么意思？", current_a)["status"] == "succeeded"
    source_turn = ask(a, drawer, "这个定义的原文在哪？", current_a)
    frozen_drawer = showing(a, drawer, current_a)
    assert frozen_drawer["entry"]["excerpt"]["text"] == direct["excerpt"]
    assert frozen_drawer["entry"]["source"]["location"] == direct["location"]
    assert frozen_drawer["entry"]["source"]["version"] == direct["version"]
    assert direct["location"] in source_turn["answer"]

    independent = start(a, chest)
    assert (
        showing(a, independent)["run_id"] is None
        and showing(a, independent)["body_key"] is None
    )
    assert asking(a, independent, "  ").status_code == 422
    operation = key()
    first = asking(a, independent, "气胸是什么意思？", operation)
    assert first.status_code == 202
    assert (
        asking(a, independent, "气胸是什么意思？", operation).json()["id"]
        == first.json()["id"]
    )
    assert asking(a, independent, "气胸是啥？", operation).status_code == 409
    assert ask(a, independent, "这个定义的原文在哪？")["status"] == "succeeded"
    assert len(showing(a, independent)["turns"]) == 2
    other = start(a, lungs)
    assert ask(a, other, "肺不张是什么意思？")["status"] == "succeeded"
    assert ask(a, other, "气胸是什么意思？")["status"] == "no_match"
    unsupported = ask(a, other, "本图左侧是否有肺不张？")
    assert unsupported["status"] == "no_basis" and unsupported["answer"] is None
    assert b.get(independent).status_code == 404
    assert b.get(SESSIONS).json()["items"] == []
    b_library = start(b, chest)
    assert ask(b, b_library, "气胸是什么意思？")["status"] == "succeeded"
    assert a.get(b_library).status_code == 404

    pending_entered, release = Event(), Event()
    delayed = "这个概念是什么意思？"

    def hold_answer(question, entry):
        if question == delayed and not pending_entered.is_set():
            pending_entered.set()
            assert release.wait(20)
            return "succeeded", "迟到的旧回答"
        return knowledge_questions.local_answer(question, entry)

    with monkeypatch.context() as fault, ThreadPoolExecutor(max_workers=1) as pool:
        fault.setattr(app.state, "knowledge_answerer", hold_answer, raising=False)
        job = pool.submit(asking, a, independent, delayed)
        try:
            assert pending_entered.wait(10)
            waiting = showing(a, independent)["turns"][-1]
            assert waiting["status"] == "pending"
            assert a.get(SESSIONS).json()["items"][0]["latest_question"] == delayed
            assert asking(a, independent, "气胸定义").status_code == 409
            assert "气胸" not in showing(a, other)["turns"][0]["answer"]
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE vision_knowledge_turns SET updated_at=now()-interval '31 seconds' WHERE id=:id"
                    ),
                    {"id": waiting["id"]},
                )
            assert showing(a, independent)["turns"][-1]["status"] == "failed"
            retry = independent + f"/turns/{waiting['id']}/retry"
            assert a.post(retry, json={"attempt": 1}).status_code == 202
            assert a.post(retry, json={"attempt": 1}).json()["attempt"] == 2
        finally:
            release.set()
        assert job.result(timeout=10).status_code == 202
    assert (
        next(t for t in showing(a, independent)["turns"] if t["id"] == waiting["id"])[
            "answer"
        ]
        != "迟到的旧回答"
    )

    first_entry = {**library_entry("v1"), "knowledge_id": "K928"}
    with engine.begin() as conn:
        version1 = register(conn, first_entry)
    article = {"knowledge_id": "K928", "version": version1}
    assert (
        a.post(f"/api/knowledge-library/entries/K928/{version1}/open").status_code
        == 200
    )
    oldest = start(a, article)
    old_answer = ask(a, oldest, "合成概念 哨兵的意思是什么？")
    assert "v1" in old_answer["answer"]
    with engine.begin() as conn:
        version2 = register(conn, {**library_entry("v2"), "knowledge_id": "K928"})
    newest = start(a, {**article, "version": version2})
    assert "v2" in ask(a, newest, "合成概念 哨兵的意思是什么？")["answer"]
    assert showing(a, oldest)["entry"]["excerpt"]["text"] == "隔离资料原文 v1"
    assert (
        a.get("/api/knowledge-library/history").json()["items"][0]["version"]
        == version1
    )
    assert {row["id"] for row in a.get(SESSIONS).json()["items"]} >= {
        x.rsplit("/", 1)[1] for x in (drawer, independent, oldest, newest)
    }
    unmatched = start(a, concepts[4])
    assert ask(a, unmatched, "这是未匹配的示例？")["status"] == "no_match"
    assert ask(a, newest, "另一个未匹配的问题？")["status"] == "no_match"
    history = a.get(SESSIONS).json()["items"]
    questions = {row["id"]: row for row in history}
    for path, version, recent in (
        (oldest, "v1", "合成概念 哨兵的意思是什么？"),
        (newest, "v2", "另一个未匹配的问题？"),
    ):
        row = questions[path.rsplit("/", 1)[1]]
        assert (row["source_version"], row["latest_question"]) == (version, recent)
    assert (
        questions[unmatched.rsplit("/", 1)[1]]["latest_question"]
        == "这是未匹配的示例？"
    )
    assert a.get(SESSIONS, params={"offset": 1}).json()["items"] == history[1:]
    assert {row["id"] for row in b.get(SESSIONS).json()["items"]} == {
        b_library.rsplit("/", 1)[1]
    }

    def summary(target, turn, origin, client=a):
        body_key = a.get(study(target) + "/followups").json()["body_key"]
        return client.post(
            study(target) + "/summary-sources",
            json={
                "kind": "knowledge_answer",
                "base": "machine",
                "knowledge_origin": origin,
                "turn_id": turn["id"],
                "body_key": body_key,
            },
        )

    drawer_summary = summary(current_a, source_turn, "study").json()["source"]
    assert summary(current_a, source_turn, "study").json()["source"] == drawer_summary
    assert summary(second_a, source_turn, "study").status_code == 404
    assert summary(current_a, source_turn, "library").status_code == 404
    assert summary(current_a, source_turn, "study", client=b).status_code == 404
    assert summary(second_a, unsupported, "library").status_code == 404
    transfer = summary(second_a, old_answer, "library").json()["source"]
    assert (
        transfer["run_id"] == second_a
        and transfer["knowledge_refs"][0]["catalog_sha256"] == version1
    )
    assert transfer["knowledge_refs"][0]["entry"]["source"]["location"] == "第 1 段"

    root = study(second_a)
    draft = a.get(root + "/draft").json()
    items = {
        f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)
    }
    body = {
        "base": draft["base"],
        "expected_revision": 0,
        "base_revision_id": None,
        "items": items,
        "note": "v28 本地知识",
        "summary": [transfer],
    }
    result = a.put(root + "/draft", json=body, headers=key())
    assert result.status_code == 200, result.text
    assert a.get(root + "/draft").json()["draft"]["content"]["summary"] == [transfer]
    removed = a.put(
        root + "/draft",
        json={**body, "expected_revision": result.json()["revision"], "summary": []},
        headers=key(),
    )
    assert removed.status_code == 200 and not a.get(root + "/draft").json()["draft"][
        "content"
    ].get("summary")
    saved = a.post(
        root + "/revisions",
        json={
            "base_revision_id": None,
            "source_digest": draft["base"],
            "items": items,
            "note": "正式知识摘要",
            "summary": [transfer],
        },
        headers=key(),
    )
    assert saved.status_code == 201, saved.text
    revision = saved.json()["revision"]["id"]
    assert a.get(root + f"/revisions/{revision}").json()["content"]["summary"] == [
        transfer
    ]
    assert report(a, root, revision)["revision"]["content"]["summary"] == [transfer]
    assert report(a, f"/api/research-runs/{original_a}", before_revision) == earlier
    assert a.post(study(current_a) + "/grounded-followups", json={}).status_code == 403
