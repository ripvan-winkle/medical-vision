"""Authenticated E3 pilot routes, registered only by an isolated app factory."""

import json
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from . import draft_followup_bases
from .e3_pilot_contract import (
    IsolatedPilot,
    WireError,
    chat,
    signed_exchange,
    signed_source,
    verify,
)
from .e3_pilot_contract import request as wire_request
from .e3_pilot_transport import WORKSPACE, SignedQuery
from .followups import context
from .identity import current, require_origin
from .review_drafts import owned_record
from .sample_learning import for_sample_input

router = APIRouter(prefix="/api/research-runs/{run_id}/e3-pilot")
QUESTIONS = {
    "definition": "胸腔积液中的液体积在哪里？", "source": "上轮定义出自哪一段？",
    "no_match_probe": "石英振荡器的标称频率是多少？",
}
NO_HITS = {"NO_MATCH", "NO_DOCUMENTS"}
PENDING = {"PROVIDER_OUTCOME_UNKNOWN", "UPSTREAM_UNAVAILABLE"}


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base: str = Field(min_length=1, max_length=100)
    body_key: str = Field(min_length=1, max_length=180)
    intent: Literal["definition", "source", "no_match_probe"]
    parent_operation_id: uuid.UUID | None = None


def capability(request, owner, run, body_key):
    if keys := request.app.state.e3_query_keys:
        if owner not in keys.owners:
            raise HTTPException(404, "E3 本机增强未开放")
        actor = keys.pseudonym("actor", str(owner))
        return IsolatedPilot(WORKSPACE, {str(owner): actor}, frozenset({1, 2}), keys.bind(actor, run, body_key)), actor
    pilot = request.app.state.e3_pilot
    if pilot is None:
        raise HTTPException(404, "隔离 E3 接口未启用")
    if not (actor := pilot.actors.get(str(owner))):
        raise HTTPException(403, "隔离课题身份未授权")
    return pilot, actor


def require_access(pilot, actor):
    if not pilot.transport.allowed(workspace_key=pilot.workspace_key, actor=actor):
        raise WireError("ACCESS_CHANGED")


def read_row(conn, owner, operation, run):
    result = conn.execute(text("""
        SELECT * FROM vision_e3_pilot_turns
        WHERE owner_id=:owner AND operation_id=:operation AND run_id=:run
    """), {"owner": owner, "operation": operation, "run": run}).mappings().first()
    if result is None:
        raise HTTPException(404, "本次知识回合不可用")
    return result


def run_context(conn, run, owner, base, body_key):
    scope = context(conn, run, owner, base)
    if scope["key"] != body_key:
        raise HTTPException(409, "正文已变化")
    source = scope["source_snapshot"]
    sample = for_sample_input(source["source_kind"], source["input_sha256"])
    if not sample or sample["sample_id"] != "sample-2":
        raise HTTPException(404, "当前影像不在 E3 隔离样例范围")
    e3 = next(item for item in scope["evidence"] if item["reference"] == "E3")
    if e3["score"] is None:
        raise HTTPException(409, "该 Run 缺少 E3 原始分数")
    return scope, {**e3, "model_version": scope["model"], "run_id": str(run), "body_key": scope["key"]}


def request_binding(pilot, conn, owner, actor, run, body):
    link = {"message": QUESTIONS[body.intent], "conversation_id": None, "first_sources": [],
            "parent_operation_id": None}
    if body.intent != "source":
        if body.parent_operation_id is not None:
            raise HTTPException(422, "首问不接受上游回合")
        return link
    if body.parent_operation_id is None:
        raise HTTPException(422, "续问缺少首问")
    prior = read_row(conn, owner, body.parent_operation_id, run)
    if (
        prior["status"] != "completed" or prior["actor"] != actor or prior["topic"] != pilot.workspace_key
        or prior["base"] != body.base or prior["body_key"] != body.body_key
        or prior["request"]["intent"] != "definition" or not prior["response"]["literature"]
    ):
        raise HTTPException(409, "上游回合与本次正文或课题不匹配")
    return {**link, "conversation_id": prior["response"]["conversation_id"],
            "first_sources": prior["response"]["literature"], "parent_operation_id": str(body.parent_operation_id)}


def project(row, source_error=None):
    value = {"operation_id": str(row["operation_id"]), "status": row["status"], "origin": "isolated",
             "record_id": str(row["record_id"]), "run_id": str(row["run_id"]),
             "body_key": row["body_key"], "topic": row["topic"], "error_code": source_error or row["error_code"]}
    value.update(intent=row["request"]["intent"], evidence=row["evidence"])
    if response := row["response"]:
        value["conversation_id"] = response["conversation_id"]
        if source_error and "raw_response" not in response:
            value["historical_literature"] = response["literature"]
        value["answer"] = {
            "text": response["text"] if not source_error else None,
            "references": ["E3"], "evidence": [row["evidence"]],
            "literature": response["literature"] if not source_error else [],
            "zero_hits": not response["literature"] and not source_error,
        }
        if not source_error and "raw_response" in response:
            value["answer"]["parent_literature"] = response["parent_literature"]
            value["assistant_message_id"] = response["assistant_message_id"]
            value["answer_sha256"] = response["answer_sha256"]
            value["raw_answer_chars"] = len(response["raw_response"])
    return value


def settle(engine, row, status, response=None, error=None):
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE vision_e3_pilot_turns SET status=:status,response=CAST(:response AS jsonb),error_code=:error
            WHERE owner_id=:owner AND operation_id=:op AND run_id=:run AND status='awaiting_receipt'
        """), {"owner": row["owner_id"], "op": row["operation_id"], "run": row["run_id"],
               "status": status, "response": json.dumps(response) if response else None, "error": error})
        return read_row(conn, row["owner_id"], row["operation_id"], row["run_id"])


def bound_row(request, run, operation):
    owner = current(request)["id"]
    with request.app.state.engine.begin() as conn:
        record = owned_record(conn, run, owner)
        row = dict(read_row(conn, owner, operation, run))
        run_context(conn, run, owner, row["base"], row["body_key"])
        pilot, actor = capability(request, owner, run, row["body_key"])
        if row["record_id"] != record or (row["actor"], row["topic"]) != (actor, pilot.workspace_key):
            raise HTTPException(404, "知识回合与身份不匹配")
    return pilot, actor, row


def authorized_projection(pilot, actor, row):
    response = row["response"]
    if not response or not response["literature"]:
        return project(row)
    try:
        require_access(pilot, actor)
        if isinstance(pilot.transport, SignedQuery):
            for citation in response["literature"] + response.get("parent_literature", []):
                signed_source(pilot, actor, citation, citation["operation_id"], citation["assistant_message_id"], citation)
        else:
            for citation in response["literature"]:
                verify(pilot, actor, response["conversation_id"], citation, citation)
        require_access(pilot, actor)
    except WireError as exc:
        return project(row, exc.code)
    except (TimeoutError, ConnectionError):
        return project(row, "UPSTREAM_UNAVAILABLE")
    return project(row)


def record_projection(request, run, operation):
    pilot, actor, row = bound_row(request, run, operation)
    try:
        require_access(pilot, actor)
        value = authorized_projection(pilot, actor, row)
    except WireError as exc:
        value = project(row, exc.code)
    except (TimeoutError, ConnectionError):
        value = project(row, "UPSTREAM_UNAVAILABLE")
    fields = ("operation_id", "run_id", "body_key", "status", "intent", "error_code", "evidence", "answer")
    return {
        "question": QUESTIONS[row["request"]["intent"]],
        "turn": {key: value[key] for key in fields if key in value},
    }


@router.get("")
def current_turns(run_id: uuid.UUID, base: str, body_key: str, request: Request):
    owner = current(request)["id"]
    try:
        with request.app.state.engine.begin() as conn:
            record = owned_record(conn, run_id, owner)
            scope, _ = run_context(conn, run_id, owner, base, body_key)
            pilot, actor = capability(request, owner, run_id, body_key)
            rows = conn.execute(text("""
                SELECT * FROM vision_e3_pilot_turns
                WHERE owner_id=:owner AND run_id=:run AND record_id=:record AND base=:base
                  AND body_key=:body_key AND actor=:actor AND topic=:topic
                ORDER BY created_at DESC, operation_id DESC LIMIT 20
            """), {"owner": owner, "run": run_id, "record": record, "base": base, "body_key": body_key,
                   "actor": actor, "topic": pilot.workspace_key}).mappings().all()
        return {"run_id": str(run_id), "body_key": body_key, "read_only": scope.get("read_only", False),
                "items": [authorized_projection(pilot, actor, row) for row in reversed(rows)]}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "隔离知识会话暂不可用") from exc


@router.post("", status_code=202)
def submit(run_id: uuid.UUID, body: Submission, request: Request,
           operation: Annotated[uuid.UUID, Header(alias="Idempotency-Key")]):
    require_origin(request)
    owner = current(request)["id"]
    engine = request.app.state.engine
    try:
        with engine.begin() as conn:
            record = owned_record(conn, run_id, owner)
            scope, evidence = run_context(conn, run_id, owner, body.base, body.body_key)
            pilot, actor = capability(request, owner, run_id, body.body_key)
            require_access(pilot, actor)
            conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 41))"),
                         {"key": f"{owner}:{operation}"})
            prior = conn.execute(text("""
                SELECT * FROM vision_e3_pilot_turns WHERE owner_id=:owner AND operation_id=:op
            """), {"owner": owner, "op": operation}).mappings().first()
            intent = body.model_dump(mode="json")
            if prior:
                if (prior["run_id"], prior["record_id"], prior["topic"], prior["actor"], prior["request"]["intent_data"]) != (
                    run_id, record, pilot.workspace_key, actor, intent,
                ):
                    raise HTTPException(409, "操作编号与原请求不一致")
            else:
                binding = request_binding(pilot, conn, owner, actor, run_id, body)
                if scope.get("read_only"):
                    raise HTTPException(409, "历史正文仅供回访")
                if body.base.startswith("draft:"):
                    draft_followup_bases.freeze(conn, run_id, owner, body.base, scope)
                conn.execute(text("""
                    INSERT INTO vision_e3_pilot_turns
                      (owner_id,operation_id,record_id,run_id,base,body_key,topic,actor,parent_operation_id,request,evidence,status)
                    VALUES (:owner,:operation,:record,:run,:base,:key,:topic,:actor,:parent,
                            CAST(:request AS jsonb),CAST(:evidence AS jsonb),'awaiting_receipt')
                """), {"owner": owner, "operation": operation, "record": record, "run": run_id,
                       "base": body.base, "key": body.body_key, "topic": pilot.workspace_key, "actor": actor,
                       "parent": body.parent_operation_id, "evidence": json.dumps(evidence),
                       "request": json.dumps({"intent": body.intent, "intent_data": intent, "binding": binding})})
            row = read_row(conn, owner, operation, run_id)
        if prior:
            return authorized_projection(pilot, actor, row)
        try:
            require_access(pilot, actor)
            reply = (
                signed_exchange(pilot, actor, operation, binding)
                if isinstance(pilot.transport, SignedQuery) else chat(pilot, actor, operation, binding)
            )
            require_access(pilot, actor)
        except (TimeoutError, ConnectionError):
            return project(row)
        except WireError as exc:
            if exc.code in PENDING:
                return project(row, exc.code)
            if exc.code in NO_HITS:
                no_match = {"conversation_id": None, "text": "本轮未取得可引用的获准资料。", "literature": []}
                return project(settle(engine, row, "completed", no_match, exc.code))
            return project(settle(engine, row, "failed", error=exc.code))
        # A session or bound draft can change while the isolation adapter is running.
        bound_row(request, run_id, operation)
        if "upstream_status" in reply:
            return {**project(row), **reply, "awaiting_exact_result": True}
        return project(settle(engine, row, "completed", reply))
    except WireError as exc:
        raise HTTPException(403, exc.code) from exc
    except (SQLAlchemyError, TimeoutError, ConnectionError) as exc:
        raise HTTPException(503, "隔离知识回合暂不可用") from exc


@router.get("/{operation_id}")
def history(run_id: uuid.UUID, operation_id: uuid.UUID, request: Request):
    try:
        pilot, actor, row = bound_row(request, run_id, operation_id)
        return authorized_projection(pilot, actor, row)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "隔离知识回合暂不可用") from exc


@router.post("/{operation_id}/receipt")
def receipt_status(run_id: uuid.UUID, operation_id: uuid.UUID, request: Request):
    require_origin(request)
    try:
        pilot, actor, row = bound_row(request, run_id, operation_id)
        if row["status"] != "awaiting_receipt":
            return authorized_projection(pilot, actor, row)
        require_access(pilot, actor)
        binding = row["request"]["binding"]
        if isinstance(pilot.transport, SignedQuery):
            try:
                proof = signed_exchange(pilot, actor, operation_id, binding, recover=True)
            except (TimeoutError, ConnectionError):
                return {**project(row), "upstream_status": "unknown", "awaiting_exact_result": True}
            except WireError as exc:
                if exc.code in NO_HITS:
                    no_match = {"conversation_id": None, "text": "本轮未取得可引用的获准资料。", "literature": []}
                    return project(settle(request.app.state.engine, row, "completed", no_match, exc.code))
                return {**project(row, exc.code), "awaiting_exact_result": True}
            bound_row(request, run_id, operation_id)
            if "upstream_status" in proof:
                return {**project(row), **proof, "awaiting_exact_result": True}
            return project(settle(request.app.state.engine, row, "completed", proof))
        try:
            result = wire_request(pilot, actor, "GET", f"/api/v1/chat-operations/{operation_id}")
        except (TimeoutError, ConnectionError):
            return {**project(row), "upstream_status": "unknown", "awaiting_exact_result": True}
        bound_row(request, run_id, operation_id)
        require_access(pilot, actor)
        conversation = result.get("conversation_id")
        expected = binding["conversation_id"]
        if (
            result.get("operation_id") != str(operation_id) or result.get("workspace_key") != pilot.workspace_key
            or result.get("mode") != "rag-chat" or type(conversation) is not int or conversation < 1
            or (expected is not None and conversation != expected)
        ):
            return {**project(row, "INVALID_RESPONSE"), "awaiting_exact_result": True}
        state = result.get("state")
        return {
            **project(row), "upstream_status": state if state in ("running", "unknown", "complete", "failed") else "unknown",
            "upstream_conversation_id": conversation, "awaiting_exact_result": True,
        }
    except WireError as exc:
        if exc.code in PENDING:
            return {**project(row, exc.code), "awaiting_exact_result": True}
        raise HTTPException(403 if exc.code == "ACCESS_CHANGED" else 409, exc.code) from exc
    except (SQLAlchemyError, TimeoutError, ConnectionError) as exc:
        raise HTTPException(503, "隔离知识回执暂不可用") from exc


@router.get("/{operation_id}/sources/{citation_id}")
def citation_source(run_id: uuid.UUID, operation_id: uuid.UUID, citation_id: str, request: Request):
    try:
        pilot, actor, row = bound_row(request, run_id, operation_id)
        require_access(pilot, actor)
        response = row["response"]
        if not response or not (cite := next((item for item in response["literature"] if item["id"] == citation_id), None)):
            raise HTTPException(404, "文献引用不存在")
        if isinstance(pilot.transport, SignedQuery):
            verified, excerpt = signed_source(pilot, actor, cite, operation_id, response["assistant_message_id"], cite)
        else:
            verified, excerpt = verify(pilot, actor, response["conversation_id"], cite, cite)
        bound_row(request, run_id, operation_id)
        require_access(pilot, actor)
        return {"citation": verified, "excerpt": excerpt, "origin": "isolated"}
    except WireError as exc:
        raise HTTPException(403 if exc.code == "ACCESS_CHANGED" else 409, exc.code) from exc
    except (SQLAlchemyError, TimeoutError, ConnectionError) as exc:
        raise HTTPException(503, "文献原文暂不可用") from exc
