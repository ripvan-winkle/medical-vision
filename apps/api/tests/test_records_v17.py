"""Continuation acceptance against a disposable PostgreSQL and synthetic data."""

import json
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api import main, research
from medical_vision_api.config import Settings
from medical_vision_api.manage import apply_migrations

ORIGIN = {"Origin": "http://127.0.0.1:15173"}


@pytest.fixture
def context(monkeypatch):
    raw = os.environ.get("VISION_V17_FIXTURE_DIR")
    if not raw:
        pytest.skip("dedicated PG15641 required")
    folder = Path(raw)
    url = os.environ["VISION_DATABASE_URL"]
    address = make_url(url)
    assert (address.host, address.port, address.database) == (
        "127.0.0.1",
        15641,
        "vision_app",
    )
    accounts = json.loads((folder / "accounts.json").read_text())
    monkeypatch.setattr(main, "recover_orphans", lambda _engine: None)
    monkeypatch.setenv(
        "VISION_V03_TEST_IMAGE_HASHES", (folder / "image-hashes").read_text()
    )
    send = httpx.Client.send

    def only_local(client, request, **kwargs):
        assert request.url.host == "testserver"
        return send(client, request, **kwargs)

    old = research.run_stage

    def stage(name, row, prior, **kwargs):
        if name == "cv":
            assert prior["prepare"]["synthetic"]
            return {
                "scores": [0.1, 0.2, None, 0.4, 0.5],
                "model": "fixture",
                "preprocessing": "fixture",
            }
        return old(name, row, prior, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", only_local)
    monkeypatch.setattr(research, "run_stage", stage)
    app = main.create_app(Settings(url), run_check_worker=False)
    with TestClient(app, headers=ORIGIN) as a:
        login(a, accounts["a"])
        yield a, accounts, app, app.state.engine


def login(client, account):
    response = client.post(
        "/api/auth/login", json={k: account[k] for k in ("username", "password")}
    )
    assert response.status_code == 200, response.text


def key(value=None):
    return {"Idempotency-Key": value or str(uuid.uuid4())}


def contract(account):
    return f"/api/research-runs/{account['second_run']}", *account["second_revisions"]


def create(client, root, source, rev=0, replace=False, operation=None):
    return client.post(
        root + "/continuation-draft",
        headers=key(operation),
        json={
            "source_revision_id": source,
            "expected_revision": rev,
            "replace": replace,
        },
    )


def save_body(draft, **overrides):
    return {
        "base_revision_id": draft["base_revision_id"],
        "source_digest": draft["base_token"],
        **draft["content"],
        "continuation_source_id": draft["continuation_source_id"],
        "continuation_draft_revision": draft["revision"],
        **overrides,
    }


def clear(client, root, draft):
    assert (
        client.post(
            root + "/draft/discard",
            json={
                "base": draft["base_token"],
                "base_revision_id": draft["base_revision_id"],
                "expected_revision": draft["revision"],
                "continuation_source_id": draft["continuation_source_id"],
            },
        ).status_code
        == 200
    )


def report(client, root, version):
    base = f"{root}/revisions/{version}/report/attempts"
    attempt = client.get(base).json()["items"][0]["id"]
    response = client.get(f"{base}/{attempt}/snapshot")
    assert response.status_code == 200, response.text
    return response.json()


def test_v1_draft_v2_base_v3_lineage_and_fixed_report(context):
    a, accounts, _, engine = context
    account = accounts["a"]
    root, v1, v2 = contract(account)
    before1 = a.get(f"{root}/revisions/{v1}").json()
    before2 = a.get(f"{root}/revisions/{v2}").json()
    assert before1["can_continue"] and not before2["can_continue"]
    assert before1["content"] != before2["content"]
    assert before1["comparison_uses_revision"] is False
    assert before2["comparison"] == {
        "id": v1,
        "number": 1,
        "texts": {ref: item["text"] for ref, item in before1["content"]["review_bindings"].items()},
    }
    saved_old = [report(a, root, v) for v in (v1, v2)]
    assert a.get(root + "/draft").json()["draft"] is None
    rejected = a.post(
        root + "/continuation-draft",
        headers=key(),
        json={"source_revision_id": v2, "expected_revision": 0},
    )
    assert rejected.status_code == 409
    op = str(uuid.uuid4())
    start = create(a, root, v1, operation=op)
    assert start.status_code == 200, start.text
    assert create(a, root, v1, operation=op).json() == start.json()
    assert create(a, root, v2, operation=op).status_code == 409
    assert a.get(root + "/continuation-operations/" + op).json() == {
        "lookup": "resolved",
        "receipt": start.json(),
    }
    assert a.get(root + "/continuation-operations/" + str(uuid.uuid4())).json() == {
        "lookup": "missing"
    }
    draft = a.get(root + "/draft").json()["draft"]
    assert draft["content"] == {key: val for key, val in before1["content"].items() if key != "review_bindings"}
    assert draft["base_revision_id"] == v2
    assert (
        draft["continuation_source_id"] == v1
        and draft["continuation_source_number"] == 1
        and draft["base_revision_number"] == 2
    )
    assert create(a, root, v1).status_code == 409
    damaged = {
        **draft["content"]["items"],
        "E1": {**draft["content"]["items"]["E1"], "opinion": "存疑", "reason": ""},
    }
    assert (
        a.post(
            root + "/revisions", headers=key(), json=save_body(draft, items=damaged)
        ).status_code
        == 422
    )
    stale_evidence = a.post(
        root + "/revisions",
        headers=key(),
        json=save_body(draft, source_digest="0" * 64),
    )
    assert (
        stale_evidence.status_code == 409
        and stale_evidence.json()["code"] == "stale_base"
    )
    assert a.get(root + "/draft").json()["draft"] == draft
    start_op = key()
    response = a.post(root + "/revisions", headers=start_op, json=save_body(draft))
    assert response.status_code == 201, response.text
    assert (
        a.post(root + "/revisions", headers=start_op, json=save_body(draft)).json()
        == response.json()
    )
    operation = a.get(
        root + "/revision-operations/" + start_op["Idempotency-Key"]
    ).json()
    assert operation["lookup"] == "resolved" and operation["receipt"] == response.json()
    v3 = response.json()["revision"]["id"]
    detail = a.get(f"{root}/revisions/{v3}").json()
    assert detail["revision"]["number"] == 3
    assert detail["revision"]["continuation_source"] == {"id": v1, "number": 1}
    assert detail["revision"]["parent"] == {"id": v2, "number": 2}
    assert detail["comparison"] == before2["comparison"]
    assert detail["content"] == before1["content"]
    assert detail["source"]["evidence"][2]["score"] is None
    selected = report(a, root, v3)
    assert selected["revision"]["continuationSource"] == {"id": v1, "number": 1}
    assert selected["revision"]["parent"] == {"id": v2, "number": 2}
    assert selected["check"]["id"] == response.json()["initial_check"]["attempt_id"]
    assert [report(a, root, v) for v in (v1, v2)] == saved_old
    with engine.connect() as conn:
        assert (
            conn.execute(
                text(
                    "SELECT count(*) FROM vision_revision_checks WHERE revision_id=:id"
                ),
                {"id": v3},
            ).scalar_one()
            == 1
        )
    noop = a.post(
        root + "/revisions", headers=key(), json=save_body(draft, base_revision_id=v3)
    )
    assert noop.status_code == 200 and noop.json()["outcome"] == "unchanged"
    clear(a, root, draft)


def test_concurrent_create_cas_sync_and_explicit_rebase(context):
    a, accounts, app, _ = context
    root, v1, _ = contract(accounts["a"])
    head = a.get(root + "/revision-head").json()
    b = TestClient(app, headers=ORIGIN)
    login(b, accounts["a"])
    assert a.cookies != b.cookies
    barrier = Barrier(2)

    def writer(client):
        barrier.wait(timeout=4)
        return create(client, root, v1)

    with ThreadPoolExecutor(max_workers=2) as pool:
        one, two = pool.submit(writer, a), pool.submit(writer, b)
        assert sorted((one.result().status_code, two.result().status_code)) == [
            200,
            409,
        ]
    draft = a.get(root + "/draft").json()["draft"]
    payload = {
        "base": draft["base_token"],
        "base_revision_id": draft["base_revision_id"],
        "expected_revision": draft["revision"],
        "continuation_source_id": v1,
        **draft["content"],
        "note": "跨会话保留的续编编辑",
    }
    sync_key = key()
    synced = a.put(root + "/draft", headers=sync_key, json=payload)
    assert synced.status_code == 200, synced.text
    assert (
        a.put(root + "/draft", headers=sync_key, json=payload).json() == synced.json()
    )
    assert (
        a.put(
            root + "/draft", headers=sync_key, json={**payload, "note": "异意图"}
        ).status_code
        == 409
    )
    current = a.get(root + "/draft").json()["draft"]
    assert current["continuation_source_id"] == v1
    assert create(a, root, v1, draft["revision"], True).status_code == 409
    change = b.post(
        root + "/revisions",
        json={
            "base_revision_id": head["latest"]["id"],
            "source_digest": head["source_digest"],
            **head["content"],
            "note": "另一会话正式保存",
        },
        headers=key(),
    )
    assert change.status_code == 201, change.text
    stale = a.post(root + "/revisions", json=save_body(current), headers=key())
    assert stale.status_code == 409 and stale.json()["code"] == "stale_base"
    assert a.get(root + "/draft").json()["draft"] == current
    latest = a.get(root + "/revision-head").json()["latest"]
    adopted = a.post(
        root + "/revisions",
        json=save_body(current, base_revision_id=latest["id"]),
        headers=key(),
    )
    assert adopted.status_code == 201, adopted.text
    history = a.get(f"{root}/revisions/{adopted.json()['revision']['id']}").json()[
        "revision"
    ]
    assert (
        history["parent"]["id"] == latest["id"]
        and history["continuation_source"]["id"] == v1
    )
    clear(a, root, current)
    b.close()


def test_cross_scope_and_changed_current_run(context):
    a, accounts, app, engine = context
    account = accounts["a"]
    root, v1, _ = contract(account)
    old_root = f"/api/research-runs/{account['runs'][0]}"
    assert create(a, root, account["revisions"][0]).status_code == 404
    assert create(a, old_root, account["revisions"][0]).status_code == 409
    assert not a.get(f"{old_root}/revisions/{account['revisions'][0]}").json()[
        "can_continue"
    ]
    for actor in ("b", "admin"):
        browser = TestClient(app, headers=ORIGIN)
        login(browser, accounts[actor])
        assert create(browser, root, v1).status_code == 404
        assert (
            browser.get(
                root + "/continuation-operations/" + str(uuid.uuid4())
            ).status_code
            == 404
        )
    anon = TestClient(app, headers=ORIGIN)
    assert create(anon, root, v1).status_code == 401
    with engine.begin() as conn:
        conn.execute(
            text("""
            UPDATE vision_sessions SET expires_at=now()-interval '1 second'
            WHERE user_id=(SELECT id FROM vision_users WHERE username=:username)
        """),
            {"username": accounts["admin"]["username"]},
        )
    assert create(browser, root, v1).status_code == 401
    response = create(a, root, v1)
    assert response.status_code == 200, response.text
    draft = a.get(root + "/draft").json()["draft"]
    head = a.get(root + "/revision-head").json()
    proof = key()
    saved = a.post(
        root + "/revisions",
        headers=proof,
        json={
            **save_body(draft, **head["content"]),
            "reanalysis_draft_revision": draft["revision"],
        },
    )
    assert saved.status_code == 200, saved.text
    launched = a.post(
        f"/api/image-records/{account['multi_record']}/runs",
        headers=key(),
        json={
            "expected_run_id": account["second_run"],
            "save_operation_id": proof["Idempotency-Key"],
        },
    )
    assert launched.status_code == 200, launched.text
    stale = a.post(root + "/revisions", json=save_body(draft), headers=key())
    assert stale.status_code == 409 and stale.json()["code"] == "stale_continuation"
    old_draft = a.get(root + "/draft").json()
    assert old_draft["draft"] == draft and old_draft["is_current_run"] is False
    ordinary_save = save_body(draft, base_revision_id=head["latest"]["id"], **head["content"])
    ordinary_save.pop("continuation_source_id")
    ordinary_save.pop("continuation_draft_revision")
    inactive_revision = a.post(root + "/revisions", json=ordinary_save, headers=key())
    assert inactive_revision.status_code == 409 and inactive_revision.json()["code"] == "stale_run"
    inactive_sync = a.put(root + "/draft", headers=key(), json={
        "base": draft["base_token"], "expected_revision": draft["revision"],
        "continuation_source_id": draft["continuation_source_id"],
        "base_revision_id": draft["base_revision_id"], **draft["content"],
    })
    assert inactive_sync.status_code == 409 and inactive_sync.json()["outcome"] == "conflict"
    assert a.get(root + "/draft").json() == old_draft


def test_real_v16_multirun_upgrade_preserves_existing_reports(context, tmp_path):
    _, _, _, outer = context
    root = Path(__file__).resolve().parents[3]
    source = tmp_path / "v16-source"
    source.mkdir()
    archive = tmp_path / "v16.tar"
    with archive.open("wb") as output:
        subprocess.run(
            [
                "git",
                "archive",
                "de28ce2f74bb96c39d584df0b44f838b2cf0227e",
                "apps/api/src",
                "apps/api/migrations",
                "scripts/acceptance/v16",
            ],
            cwd=root,
            stdout=output,
            check=True,
        )
    subprocess.run(["tar", "-xf", str(archive), "-C", str(source)], check=True)
    legacy = "vision_v17_legacy_" + uuid.uuid4().hex[:10]
    with outer.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {legacy}")
    address = outer.url.set(database=legacy)
    old_script = source / "scripts/acceptance/v16/seed_station.py"
    # Only adapt the test launcher locations. Application code and migrations remain from the commit.
    old_script.write_text(
        old_script.read_text()
        .replace("15631 if", "15641 if")
        .replace(
            '    "vision_app",\n    "vision_app",',
            f'    "{legacy}",\n    "vision_app",',
        )
    )
    alt = source / "scripts/acceptance/v16/seed_second_check.py"
    alt.write_text(alt.read_text().replace('15631, "vision_app"', f'15641, "{legacy}"'))
    work = tmp_path / "isolated-data"
    (work / "images").mkdir(parents=True)
    env = {
        **os.environ,
        "PYTHONPATH": str(source / "apps/api/src"),
        "VISION_DATABASE_URL": address.render_as_string(hide_password=False),
        "VISION_LEGACY_DATABASE_URL": address.render_as_string(hide_password=False),
        "VISION_IMAGE_ROOT": str(work / "images"),
        "VISION_V16_FIXTURE_DIR": str(work),
    }
    subprocess.run(
        [sys.executable, str(old_script)],
        cwd=source,
        env=env,
        check=True,
        timeout=25,
        capture_output=True,
    )
    before = subprocess.run(
        [sys.executable, str(root / "scripts/acceptance/v17/read_legacy_snapshot.py")],
        cwd=source,
        env=env,
        check=True,
        timeout=25,
        text=True,
        capture_output=True,
    )
    snapshots = json.loads(before.stdout)
    assert len(snapshots) == 5
    engine = create_engine(address)
    with engine.begin() as conn:
        apply_migrations(conn, root / "apps/api/migrations")
        apply_migrations(conn, root / "apps/api/migrations")
        assert (
            conn.execute(
                text(
                    "SELECT count(*) FROM vision_revisions WHERE continuation_source_id IS NOT NULL"
                )
            ).scalar_one()
            == 0
        )
    account = json.loads((work / "accounts.json").read_text())["a"]
    app = main.create_app(
        Settings(address.render_as_string(hide_password=False)), run_check_worker=False
    )
    with TestClient(app, headers=ORIGIN) as new:
        login(new, account)
        assert {path: new.get(path).json() for path in snapshots} == snapshots
    engine.dispose()


def test_cumulative_knowledge_conversation_summary_and_record_navigation(context):
    client, accounts, _, engine = context
    account = accounts["a"]
    run = account["runs"][4]
    route = f"/api/research-runs/{run}"
    record = client.get(route).json()["record_id"]
    with engine.connect() as conn:
        before = conn.execute(
            text("SELECT count(*) FROM vision_research_attempts")
        ).scalar_one()
    reply = client.get(route + "/v10-local-explanation")
    assert reply.status_code == 200, reply.text
    items = reply.json()["items"]
    assert [item["focus"] for item in items] == [f"E{i}" for i in range(1, 6)]
    for item in items:
        assert item["knowledge_refs"]
        catalog = item["knowledge_refs"][0]["catalog_sha256"]
        original = client.get(
            f"{route}/v10-local-knowledge/{item['focus']}",
            params={"catalog_sha256": catalog},
        )
        assert original.status_code == 200 and original.json()["excerpt"]
    invalid = client.get(
        f"{route}/v10-local-knowledge/E1", params={"catalog_sha256": "0" * 64}
    )
    assert invalid.status_code == 409
    for question in ("E1 的分数及肺不张的概念是什么？", "这个分数意味着什么？"):
        response = client.post(
            route + "/followups",
            json={"base": "machine", "question": question},
            headers=key(),
        )
        assert response.status_code == 202, response.text
    turns = client.get(route + "/followups").json()["items"]
    assert len(turns) == 2 and all(turn["status"] == "succeeded" for turn in turns)
    assert all("E1" in turn["answer"]["references"] for turn in turns)
    answer = client.post(
        route + "/summary-sources",
        json={"kind": "answer", "base": "machine", "turn_id": turns[0]["id"]},
    )
    assert answer.status_code == 200, answer.text
    original = client.get(route + "/draft").json()
    body = {
        "base": original["base"],
        "expected_revision": 0,
        "base_revision_id": None,
        "items": {
            f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
            for i in range(1, 6)
        },
        "note": "累积回归草稿",
        "summary": [answer.json()["source"]],
    }
    response = client.put(route + "/draft", json=body, headers=key())
    assert response.status_code == 200, response.text
    assert (
        client.get(route + "/draft").json()["draft"]["content"]["summary"]
        == body["summary"]
    )
    removed = client.put(
        route + "/draft",
        json={**body, "expected_revision": response.json()["revision"], "summary": []},
        headers=key(),
    )
    assert removed.status_code == 200 and not client.get(route + "/draft").json()[
        "draft"
    ]["content"].get("summary")
    detail = client.get(f"/api/image-records/{record}").json()
    result = client.put(
        f"/api/image-records/{record}/organization",
        json={
            "expected_version": detail["metadata_version"],
            "display_name": "累积合成改名",
        },
    )
    assert result.status_code == 200
    result = client.put(
        f"/api/image-records/{record}/organization",
        json={"expected_version": result.json()["metadata_version"], "archived": True},
    )
    assert result.status_code == 200
    assert all(
        item["id"] != record
        for item in client.get("/api/image-records-recent").json()["items"]
    )
    assert (
        client.put(
            f"/api/image-records/{record}/organization",
            json={
                "expected_version": result.json()["metadata_version"],
                "archived": False,
            },
        ).status_code
        == 200
    )
    with engine.connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM vision_research_attempts")
            ).scalar_one()
            == before
        )
