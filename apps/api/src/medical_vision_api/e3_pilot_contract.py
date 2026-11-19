"""Native V6.4 wire shapes exercised through an injected isolated transport."""

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .e3_pilot_transport import CHAT, request_bytes


class WireError(Exception):
    def __init__(self, code):
        self.code = code


class Transport(Protocol):
    def allowed(self, *, workspace_key: str, actor: str) -> bool: ...
    def request(self, method: str, path: str, actor: str, payload: dict | None = None) -> tuple[int, dict]: ...


@dataclass(frozen=True)
class IsolatedPilot:
    workspace_key: str
    actors: Mapping[str, str]
    allowed_documents: frozenset[int]
    transport: Transport

    def __post_init__(self):
        if not self.workspace_key or not self.allowed_documents or not self.actors or not all(self.actors.values()):
            raise ValueError("pilot workspace, independent actors and documents required")
        if len(set(self.actors.values())) != len(self.actors):
            raise ValueError("pilot actors must be independent")


class NativeLocator(BaseModel):
    model_config = ConfigDict(strict=True)
    document_id: int = Field(gt=0)
    chunk_index: int = Field(ge=0)


class VerifiedSource(NativeLocator):
    filename: str = Field(min_length=1, max_length=512)
    content: str = Field(min_length=1, max_length=4000)
    page_start: int | None = Field(default=None, ge=1)
    page_end: int | None = Field(default=None, ge=1)
    section_label: str | None = Field(default=None, max_length=240)


def request(pilot, actor, method, path, payload=None):
    status, value = pilot.transport.request(method, path, actor, payload)
    if not isinstance(value, dict):
        raise WireError("INVALID_RESPONSE")
    if status != 200:
        detail = value.get("detail")
        code = detail.get("code") if isinstance(detail, dict) else None
        if (status, code) in {
            (404, "NO_MATCH"), (404, "NO_DOCUMENTS"), (403, "ACCESS_CHANGED"),
            (409, "EVIDENCE_CHANGED"), (409, "PROVIDER_OUTCOME_UNKNOWN"), (404, "OPERATION_NOT_FOUND"),
        }:
            raise WireError(code)
        if status in (401, 403):
            raise WireError("ACCESS_CHANGED")
        raise WireError("UPSTREAM_UNAVAILABLE")
    return value


def verify(pilot, actor, conversation, locator, expected=None):
    locator = NativeLocator.model_validate(locator)
    if locator.document_id not in pilot.allowed_documents:
        raise WireError("EVIDENCE_CHANGED")
    try:
        value = request(
            pilot, actor, "POST", f"/api/v1/conversations/{conversation}/citations/verify",
            locator.model_dump(),
        )
    except WireError as exc:
        if exc.code in {"NO_MATCH", "NO_DOCUMENTS"}:
            raise WireError("EVIDENCE_CHANGED") from exc
        raise
    try:
        source = VerifiedSource.model_validate(value)
    except ValidationError:
        raise WireError("EVIDENCE_CHANGED") from None
    if ((source.document_id, source.chunk_index) != (locator.document_id, locator.chunk_index)
        or not source.content.strip()
        or (source.page_start is not None and source.page_end is not None and source.page_start > source.page_end)):
        raise WireError("EVIDENCE_CHANGED")
    raw = source.model_dump()
    digest = hashlib.sha256(json.dumps(raw, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    frozen = {key: val for key, val in raw.items() if key != "content"}
    frozen.update(id=f"{source.document_id}:{source.chunk_index}", sha256=digest)
    if expected is not None and frozen != expected:
        raise WireError("EVIDENCE_CHANGED")
    return frozen, source.content


def chat(pilot, actor, operation, binding):
    payload = {"message": binding["message"], "workspace_key": pilot.workspace_key, "operation_id": str(operation)}
    parent_conversation = binding["conversation_id"]
    if parent_conversation is not None:
        payload["conversation_id"] = parent_conversation
    conversation = parent_conversation
    reply = None
    try:
        reply = request(pilot, actor, "POST", "/api/v1/rag-chat", payload)
    except WireError as exc:
        if exc.code != "NO_MATCH" or not binding["first_sources"]:
            raise
    if reply is not None:
        conversation = reply.get("conversation_id")
        if (
            type(conversation) is not int or conversation < 1 or reply.get("workspace_key") != pilot.workspace_key
            or (parent_conversation is not None and conversation != parent_conversation)
            or type(reply.get("used_knowledge_base")) is not bool
        ):
            raise WireError("INVALID_RESPONSE")
    if binding["first_sources"]:
        # The returned candidates of the continuation never replace the first turn's actual evidence.
        sources = [verify(pilot, actor, conversation, cite, cite)[0] for cite in binding["first_sources"]]
        answer = "请逐条核对首轮实际引用的文献片段和原文位置。"
    else:
        if reply is None or not reply["used_knowledge_base"]:
            raise WireError("NO_MATCH")
        found = reply.get("citations")
        if not isinstance(found, list) or len(found) > 5:
            raise WireError("INVALID_RESPONSE")
        if not found:
            raise WireError("NO_MATCH")
        try:
            sources = [verify(pilot, actor, conversation, cite)[0] for cite in found]
        except ValidationError:
            raise WireError("EVIDENCE_CHANGED") from None
        if len({cite["id"] for cite in sources}) != len(sources):
            raise WireError("INVALID_RESPONSE")
        answer = reply.get("response")
        if not isinstance(answer, str) or not answer.strip() or len(answer) > 500:
            raise WireError("INVALID_RESPONSE")
    return {"conversation_id": conversation, "text": answer, "literature": sources}


def signed_payload(pilot, operation, binding):
    payload = {"message": binding["message"], "workspace_key": pilot.workspace_key, "operation_id": str(operation)}
    if binding["conversation_id"] is not None:
        payload.update(conversation_id=binding["conversation_id"], parent_operation_id=binding["parent_operation_id"])
    return payload


class SignedSource(VerifiedSource):
    source_generation: str = Field(pattern=r"^[0-9a-f-]{36}$")
    source_revision: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def signed_source(pilot, actor, locator, operation, assistant, expected=None):
    try:
        target = NativeLocator.model_validate(locator)
        if target.document_id not in pilot.allowed_documents:
            raise WireError("EVIDENCE_CHANGED")
        wire = request(pilot, actor, "POST", f"/api/v1/vision-e3/operations/{operation}/citations/verify", {
            **target.model_dump(), "assistant_message_id": assistant,
        })
        source = SignedSource.model_validate(wire)
        if (
            (source.document_id, source.chunk_index) != (target.document_id, target.chunk_index)
            or not source.content.strip()
            or (source.page_start is not None and source.page_end is not None and source.page_start > source.page_end)
        ):
            raise WireError("EVIDENCE_CHANGED")
        frozen = source.model_dump(exclude={"content"})
        frozen.update(id=f"{source.document_id}:{source.chunk_index}",
                      operation_id=str(operation), assistant_message_id=assistant,
                      excerpt_sha256=hashlib.sha256(source.content.encode()).hexdigest())
        if expected is not None and frozen != expected:
            raise WireError("EVIDENCE_CHANGED")
        return frozen, source.content
    except ValidationError:
        raise WireError("EVIDENCE_CHANGED") from None
    except WireError as exc:
        if exc.code in {"NO_MATCH", "NO_DOCUMENTS", "OPERATION_NOT_FOUND"}:
            raise WireError("EVIDENCE_CHANGED") from exc
        raise


def signed_exchange(pilot, actor, operation, binding, *, recover=False):
    payload = signed_payload(pilot, operation, binding)
    if recover:
        reply = request(pilot, actor, "GET", f"/api/v1/chat-operations/{operation}")
    else:
        reply = request(pilot, actor, "POST", CHAT, payload)
    if (
        reply.get("operation_id") != str(operation) or reply.get("workspace_key") != pilot.workspace_key
        or reply.get("mode") != "rag-chat"
        or reply.get("request_sha256") != hashlib.sha256(request_bytes(payload)).hexdigest()
        or reply.get("vision_body_sha256") != pilot.transport.body_digest
    ):
        raise WireError("INVALID_RESPONSE")
    conversation = reply.get("conversation_id")
    expected = binding["conversation_id"]
    if conversation is not None and (type(conversation) is not int or conversation < 1):
        raise WireError("INVALID_RESPONSE")
    if conversation is not None and expected is not None and conversation != expected:
        raise WireError("INVALID_RESPONSE")
    if reply.get("exact") is not True:
        state = reply.get("state")
        if state == "failed" and reply.get("error_code") in {"NO_MATCH", "NO_DOCUMENTS", "ACCESS_CHANGED", "EVIDENCE_CHANGED"}:
            raise WireError(reply["error_code"])
        return {"upstream_status": state if state in ("running", "unknown", "complete", "failed") else "unknown"}
    assistant = reply.get("assistant_message_id")
    answer = reply.get("response")
    display = reply.get("display_response")
    if (
        reply.get("state") != "complete" or conversation is None or type(assistant) is not int or assistant < 1
        or reply.get("parent_operation_id") != binding["parent_operation_id"]
        or (expected is not None and conversation != expected)
        or not isinstance(answer, str) or not answer.strip() or len(answer.encode()) > 65536
        or hashlib.sha256(answer.encode()).hexdigest() != reply.get("answer_sha256")
        or not isinstance(display, str) or not display.strip() or len(display) > 500
    ):
        raise WireError("INVALID_RESPONSE")
    if reply.get("used_knowledge_base") is not True:
        raise WireError("NO_MATCH")
    candidates = reply.get("citations")
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 5:
        raise WireError("INVALID_RESPONSE")
    sources = []
    display_sources = []
    for item in candidates:
        snapshot, excerpt = signed_source(pilot, actor, item, operation, assistant)
        try:
            expected_source = SignedSource.model_validate(item)
        except ValidationError:
            raise WireError("EVIDENCE_CHANGED") from None
        if expected_source.content != excerpt or any(
            snapshot[key] != value for key, value in expected_source.model_dump(exclude={"content"}).items()
        ):
            raise WireError("EVIDENCE_CHANGED")
        sources.append(snapshot)
        display_sources.append((snapshot, excerpt))
    if len({item["id"] for item in sources}) != len(sources):
        raise WireError("INVALID_RESPONSE")
    for source in binding["first_sources"]:
        signed_source(pilot, actor, source, source["operation_id"], source["assistant_message_id"], source)
    if binding["first_sources"]:
        keys = ("id", "source_generation", "source_revision", "excerpt_sha256")
        first = {tuple(citation[key] for key in keys) for citation in binding["first_sources"]}
        if any(tuple(citation[key] for key in keys) not in first for citation in sources):
            raise WireError("EVIDENCE_CHANGED")
    if display != expected_display(display_sources, followup=expected is not None):
        raise WireError("EVIDENCE_CHANGED")
    return {"conversation_id": conversation, "assistant_message_id": assistant,
            "text": display, "raw_response": answer, "answer_sha256": reply["answer_sha256"],
            "literature": sources, "parent_literature": binding["first_sources"]}


def expected_display(sources, *, followup):
    if followup:
        locations = []
        for source, _ in sources:
            start, end, section = source["page_start"], source["page_end"], source["section_label"]
            if start is not None and end is not None and section:
                pages = str(start) if start == end else f"{start}–{end}"
                locations.append(f"{source['filename']} 第 {pages} 页「{section}」")
        if locations:
            return "本轮复核的出处为" + "、".join(locations) + "。"
    else:
        for _, excerpt in sources:
            normalized = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", excerpt)
            for sentence in re.split(r"[。！\n]", normalized):
                if len(sentence) <= 160 and all(
                    term in sentence for term in ("胸膜腔", "脏层胸膜", "壁层胸膜", "之间")
                ):
                    return f"原文记载「{sentence.strip()}」。"
    raise WireError("EVIDENCE_CHANGED")
