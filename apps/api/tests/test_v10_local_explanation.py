import copy
import uuid
from contextlib import nullcontext
from types import SimpleNamespace

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from medical_vision_api import v10_local_routes as routes
from medical_vision_api.knowledge_retrieval import retrieve_by_label
from medical_vision_api.run_contract import evidence_items
from medical_vision_api.v10_local_explanation import make_stub, validate_stub


def context():
    run = str(uuid.uuid4())
    evidence = evidence_items([0.0, 0.12, None, 0.4, 0.5])
    knowledge = retrieve_by_label("肺不张")
    output = make_stub(run, evidence, "E1", knowledge)
    return run, evidence, knowledge, output


def test_evidence_and_knowledge_cannot_be_forged():
    run, evidence, knowledge, output = context()
    validate = lambda value: validate_stub(
        value, run_id=run, evidence=evidence, focus="E1", retrieval=knowledge
    )
    assert validate(output) == []
    for mutate, issue in (
        (
            lambda x: x["evidence_refs"][0].update(run_id=str(uuid.uuid4())),
            "evidence_reference_mismatch",
        ),
        (
            lambda x: x["evidence_refs"][0].update(score=0.9),
            "evidence_reference_mismatch",
        ),
        (
            lambda x: x["evidence_refs"][0].update(score=False),
            "evidence_reference_mismatch",
        ),
        (
            lambda x: x["evidence_refs"][0].update(label="气胸"),
            "evidence_reference_mismatch",
        ),
        (
            lambda x: x["knowledge_refs"][0].update(knowledge_id="K2"),
            "knowledge_reference_mismatch",
        ),
        (
            lambda x: x["knowledge_refs"][0].update(corpus_version="other"),
            "knowledge_reference_mismatch",
        ),
        (
            lambda x: x["knowledge_refs"][0].update(catalog_sha256="0" * 64),
            "knowledge_reference_mismatch",
        ),
        (lambda x: x.update(knowledge_text="REVIEW_CANARY_01"), "output_mismatch"),
    ):
        candidate = copy.deepcopy(output)
        mutate(candidate)
        assert issue in validate(candidate)
    absent = {**knowledge, "status": "no_match", "entries": []}
    assert "knowledge_reference_mismatch" in validate_stub(
        output, run_id=run, evidence=evidence, focus="E1", retrieval=absent
    )


def test_no_match_and_read_failure_are_distinct():
    run, evidence, knowledge, _ = context()
    for status, phrase in (("no_match", "没有"), ("read_failed", "读取失败")):
        value = make_stub(
            run, evidence, "E1", {**knowledge, "status": status, "entries": []}
        )
        assert value["knowledge_refs"] == [] and phrase in value["knowledge_text"]
        assert value["score"] == 0 and value["display_score"] == "0.0000"


def test_direct_endpoint_owner_and_negative_references(monkeypatch):
    run, evidence, knowledge, output = context()
    owner = uuid.uuid4()
    app = FastAPI()
    app.include_router(routes.router)
    app.state.engine = SimpleNamespace(
        connect=lambda: nullcontext(
            SimpleNamespace(
                execute=lambda *args: SimpleNamespace(
                    scalar_one_or_none=lambda: evidence
                )
            )
        )
    )

    def identity(request):
        if request.headers.get("x-test-user") != "a":
            raise HTTPException(401, "请登录")
        return {"id": owner}

    def get_owned(conn, target, user):
        if str(target) != run or user != owner:
            raise HTTPException(404, "不存在")
        return {}

    monkeypatch.setattr(routes, "current", identity)
    monkeypatch.setattr(routes, "require_origin", lambda request: None)
    monkeypatch.setattr(routes, "get_owned", get_owned)
    monkeypatch.setattr(routes, "retrieve_by_label", lambda label: knowledge)
    body = {"focus": "E1", "candidate": output}
    with TestClient(app) as client:
        path = f"/api/research-runs/{run}/v10-local-check"
        read_path = f"/api/research-runs/{run}/v10-local-explanation"
        assert client.get(read_path).status_code == 401
        original_retriever = routes.retrieve_by_label
        monkeypatch.setattr(routes, "retrieve_by_label", retrieve_by_label)
        assert (
            client.get(read_path, headers={"x-test-user": "a"}).json()["source"]
            == "v10_local_stub"
        )
        source_path = f"/api/research-runs/{run}/v10-local-knowledge/E1"
        assert (
            client.get(
                source_path,
                params={"catalog_sha256": knowledge["catalog_sha256"]},
                headers={"x-test-user": "a"},
            ).status_code
            == 200
        )
        assert (
            client.get(
                source_path,
                params={"catalog_sha256": "0" * 64},
                headers={"x-test-user": "a"},
            ).status_code
            == 409
        )
        monkeypatch.setattr(routes, "retrieve_by_label", original_retriever)
        assert client.post(path, json=body).status_code == 401
        assert (
            client.post(
                f"/api/research-runs/{uuid.uuid4()}/v10-local-check",
                json=body,
                headers={"x-test-user": "a"},
            ).status_code
            == 404
        )
        assert (
            client.post(path, json=body, headers={"x-test-user": "a"}).status_code
            == 200
        )
        forged = copy.deepcopy(body)
        forged["candidate"]["evidence_refs"][0]["run_id"] = str(uuid.uuid4())
        assert (
            client.post(path, json=forged, headers={"x-test-user": "a"}).status_code
            == 422
        )
        forged = copy.deepcopy(body)
        forged["candidate"]["knowledge_refs"][0]["corpus_version"] = "wrong"
        assert (
            client.post(path, json=forged, headers={"x-test-user": "a"}).status_code
            == 422
        )
        monkeypatch.setattr(
            routes,
            "retrieve_by_label",
            lambda label: {**knowledge, "status": "no_match", "entries": []},
        )
        assert (
            client.post(path, json=body, headers={"x-test-user": "a"}).status_code
            == 422
        )
