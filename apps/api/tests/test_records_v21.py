"""Integrated v0.21 registry, ownership and draft conversation regressions."""

from fastapi.testclient import TestClient
from sqlalchemy import text
from test_records_v17 import ORIGIN, context, contract, key, login, report  # noqa: F401

from medical_vision_api.knowledge_library import register


def library_entry(version):
    return {
        "knowledge_id": "K901",
        "label": "合成概念 哨兵",
        "corpus_version": f"fixture-{version}",
        "concept": {"text": f"测试概念说明 {version}"},
        "excerpt": {"text": f"隔离资料原文 {version}"},
        "limitation": "用于产品验证。",
        "source": {"title":"合成文档", "organization":"测试资料", "version":version,
                   "location":"第 1 段", "url":"https://example.org/v21-source"},
        "license":{"name":"测试许可","url":"https://example.org/v21-license"},
    }


def sync(client, root, payload):
    response = client.put(root + "/draft", headers=key(), json=payload)
    assert response.status_code == 200, response.text
    return response.json()["revision"]


def ask(client, root, base, question, expected=None):
    data = {"base": base, "question": question}
    if expected:
        data["body_key"] = expected
    response = client.post(root+"/followups", headers=key(), json=data)
    assert response.status_code == 202, response.text
    identifier = response.json()["id"]
    listing = client.get(root+"/followups", params={"base":base}).json()
    turn = next(item for item in listing["items"] if item["id"] == identifier)
    assert turn["status"] == "succeeded", turn
    return turn


def test_library_and_immutable_draft_conversations(context):  # noqa: F811
    a, accounts, app, engine = context
    b = TestClient(app, headers=ORIGIN)
    login(b, accounts["b"])
    root, v1, v2 = contract(accounts["a"])
    b_root = "/api/research-runs/" + accounts["b"]["runs"][0]
    library = "/api/knowledge-library"
    assert a.get(library+"/search",params={"q":" "}).json()["status"] == "empty"
    assert a.get(library+"/search",params={"q":"无匹配zzzzzz"}).json()["status"] == "no_match"
    packed = a.get(library+"/search",params={"q":"pneumothorax"}).json()
    assert packed["items"][0]["knowledge_id"] == "K4"

    with engine.begin() as conn:
        first = register(conn, library_entry("v1"))
        assert register(conn, library_entry("v1")) == first
    published = a.get(library+"/search",params={"q":"合成概念 哨兵"}).json()
    assert published["items"][0]["version"] == first
    first_path = f"{library}/entries/K901/{first}/open"
    assert a.post(first_path).json()["excerpt"]["text"] == "隔离资料原文 v1"
    assert b.get(library+"/history").json()["items"] == []
    assert b.post(first_path).status_code == 200

    head = a.get(root+"/revision-head").json()
    payload = {
        "base":head["source_digest"],"base_revision_id":v2,"expected_revision":0,
        "items":head["content"]["items"],"note":"v21 合成", "summary":[],
    }
    payload["items"]["E1"]["text"] = "合成草稿一。"
    draft1 = sync(a,root,payload)
    body1 = a.get(root+"/followup-bases").json()["current"]["key"]
    assert body1.startswith(f"draft:{draft1}:")
    question = "E1 正文写了什么？"
    machine = ask(a,root,"machine",question)
    first_formal = ask(a,root,v1,question)
    second_formal = ask(a,root,v2,question)
    assert len({x["answer"]["text"] for x in (machine,first_formal,second_formal)}) == 3
    first_turn = ask(a,root,body1,question,body1)
    assert "合成草稿一。" in first_turn["answer"]["text"]
    knowledge = ask(a,root,body1,"肺不张是什么意思？",body1)

    payload["expected_revision"] = draft1
    payload["items"]["E1"]["text"] = "合成草稿二。"
    draft2 = sync(a,root,payload)
    choices = a.get(root+"/followup-bases").json()
    body2 = choices["current"]["key"]
    assert body2.startswith(f"draft:{draft2}:") and body2 != body1
    assert choices["history"] == [{"key":body1,"revision":draft1}]
    conversations = {item["base"]: item for item in choices["conversations"]}
    assert set(conversations) == {"machine", v1, v2, body1}
    assert conversations[body1]["body_key"] == body1 and conversations[body1]["turns"] == 2
    assert conversations[v1]["label"] == "已保存版本 v1"
    assert conversations["machine"]["body_key"] == "machine:" + head["source_digest"]
    formal_listing = a.get(root+"/followups", params={"base":v1, "history_view":True}).json()
    assert formal_listing["read_only"] and formal_listing["items"] == [first_formal]
    assert formal_listing["body_key"] == conversations[v1]["body_key"]
    assert a.post(root+"/followups",headers=key(),json={
        "base":"machine", "body_key":conversations[v1]["body_key"], "question":question,
    }).status_code == 409
    history = a.get(root+"/followups",params={"base":body1}).json()
    assert history["read_only"] and history["items"][0] == first_turn
    assert "合成草稿二。" in ask(a,root,body2,question,body2)["answer"]["text"]
    assert a.post(root+"/followups",headers=key(),json={"base":body1,"question":question}).status_code == 409
    snapshot_path = f"{root}/followups/{knowledge['id']}/knowledge/K1"
    assert a.get(snapshot_path,params={"base":body1}).json()["snapshot"]["reference"] == "K1"
    assert b.get(snapshot_path,params={"base":body1}).status_code == 404
    assert a.get(snapshot_path,params={"base":body2}).status_code == 404
    assert a.get(b_root+"/followup-bases").status_code == 404
    assert b.get(root+"/followup-bases").status_code == 404
    assert b.get(root+"/followups",params={"base":body1}).status_code == 404

    def add(target, data):
        response = a.post(target+"/summary-sources",json=data)
        assert response.status_code == 200, response.text
        return response.json()["source"]

    historic_request = {"kind":"answer","base":body1,"body_key":body1,"turn_id":first_turn["id"]}
    old_turn = add(root,historic_request)
    assert add(root,historic_request) == old_turn and old_turn["body_key"] == body1
    transfer = {"kind":"knowledge","base":"machine","body_key":"machine:"+head["source_digest"],
                "reference":"K901","display_sha256":first,"knowledge_mode":"library"}
    old_book = add(root,transfer)
    assert add(root,transfer) == old_book
    assert b.post(root+"/summary-sources",json=transfer).status_code == 404
    assert a.post(root+"/summary-sources",json={**transfer,"body_key":body2}).status_code == 409

    def save(parent, sources):
        response = a.post(root+"/revisions",headers=key(),json={
            "base_revision_id":parent,"source_digest":head["source_digest"],
            "items":payload["items"],"note":payload["note"],"summary":sources,
        })
        assert response.status_code == 201, response.text
        return response.json()["revision"]["id"]

    old = save(v2,[old_turn, old_book])
    old_check_path = f"{root}/revisions/{old}/check"
    old_pending = a.get(old_check_path).json()["check"]
    assert old_pending["status"] == "queued"
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE vision_revision_checks
            SET status='failed'
            WHERE id=:id
        """), {"id": old_pending["id"]})
        conn.execute(text("""
            INSERT INTO vision_check_runtime
                (attempt_id,execution_token,lease_until,hard_deadline,started_at,finished_at,error_code)
            VALUES (:id,gen_random_uuid(),now(),now(),now(),now(),'local_failure')
        """), {"id": old_pending["id"]})
    old_failed = a.get(old_check_path).json()["check"]
    assert old_failed["id"] == old_pending["id"] and old_failed["status"] == "failed"
    old_report = report(a,root,old)
    with engine.begin() as conn:
        new_version = register(conn, library_entry("v2"))
    assert new_version != first
    latest = a.get(library+"/search",params={"q":"合成概念 哨兵"}).json()["items"][0]
    assert latest["version"] == new_version and latest["excerpt"]["text"] == "隔离资料原文 v2"
    assert a.post(f"{library}/entries/K901/{new_version}/open").status_code == 200
    a_versions = {entry["version"] for entry in a.get(library+"/history").json()["items"]}
    b_versions = {entry["version"] for entry in b.get(library+"/history").json()["items"]}
    assert a_versions == {first,new_version} and b_versions == {first}
    assert a.post(first_path).json()["excerpt"]["text"] == "隔离资料原文 v1"
    new_book = add(root,{**transfer,"display_sha256":new_version})
    new = save(old,[old_turn, new_book])
    new_check = a.get(f"{root}/revisions/{new}/check").json()["check"]
    assert new_check["id"] != old_failed["id"] and new_check["status"] == "queued"
    assert a.get(old_check_path).json()["check"] == old_failed
    assert report(a,root,old) == old_report
    assert old_report["revision"]["content"]["summary"][1]["knowledge_refs"][0]["entry"]["excerpt"]["text"] == "隔离资料原文 v1"
    assert report(a,root,new)["revision"]["content"]["summary"][1]["knowledge_refs"][0]["entry"]["excerpt"]["text"] == "隔离资料原文 v2"
