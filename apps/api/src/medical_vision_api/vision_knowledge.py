"""Vision's isolated five-label knowledge protocol and durable receipt handling."""

import hashlib
import hmac
import json
import re
import ssl
import time
import unicodedata
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import text

from .e3_pilot_transport import QueryKeys, request_bytes
from .followup_intent import mass_size_requested
from .mass_size import MASS_SIZE
from .public_learning import (
    PNEUMOTHORAX_MECHANISM,
    PNEUMOTHORAX_SYMPTOMS,
    SYMPTOM_WORDS,
)
from .symptom_knowledge import pneumothorax_symptoms

PREFIX = "/api/v1/vision-knowledge"
MARKER = "vision_knowledge"
RECEIPT_RECHECK_WINDOW = timedelta(seconds=30)
PROTOCOL = "vision-knowledge-v1"
SCOPE_FIELDS = ("actor", "record", "run", "conversation", "body-revision")
HEX_DIGEST = r"[0-9a-f]{64}"


@dataclass(frozen=True)
class KnowledgeClient:
    keys: QueryKeys
    transport: httpx.BaseTransport | None = field(default=None, repr=False)
    base_url: str | None = None
    tls_context: ssl.SSLContext | None = field(default=None, repr=False)

    def actor(self, owner):
        return self._opaque("actor", owner)

    def _opaque(self, kind, value):
        digest = hmac.digest(self.keys.scope_secret, f"{PROTOCOL}/{kind}/{value}".encode(), "sha256")
        return str(uuid.UUID(bytes=digest[:16], version=4))

    def body_revision(self, run, body):
        return hmac.digest(self.keys.scope_secret, f"{PROTOCOL}/revision/{run}/{body}".encode(), "sha256").hex()

    def scope(self, owner, record, run, body):
        return {
            "actor": self.actor(owner),
            "record": self._opaque("record", record),
            "run": self._opaque("run", run),
            "conversation": self._opaque("conversation", f"{owner}/{record}"),
            "body-revision": self.body_revision(run, body),
        }

    def opaque_operation(self, scope, operation):
        prepared = "/".join((PROTOCOL, "operation", scope["run"], scope["body-revision"], str(operation)))
        digest = hmac.digest(self.keys.scope_secret, prepared.encode(), "sha256")
        return uuid.UUID(bytes=digest[:16], version=4)

    def request(self, scope, operation, *, payload=None, citation=None, progress=False, after_seq=None):
        operation = str(uuid.UUID(str(operation)))
        if citation is not None and not re.fullmatch(HEX_DIGEST, citation):
            raise ValueError("Invalid citation reference")
        if progress and (payload is not None or citation is not None):
            raise ValueError("Progress must be a separate read")
        if after_seq is not None and (not progress or type(after_seq) is not int or not 0 <= after_seq <= 12):
            raise ValueError("Invalid progress cursor")
        if payload is not None:
            method, path = "POST", f"{PREFIX}/queries"
        else:
            method, path = "GET", f"{PREFIX}/operations/{operation}"
            if citation is not None:
                path += f"/citations/{citation}"
            if progress:
                path += "/progress"
                if after_seq is not None:
                    path += f"/wait/{after_seq}"
        raw = request_bytes(payload)
        stamp = str(int(time.time()))
        fields = "\n".join((PROTOCOL, method, path, *(scope[key] for key in SCOPE_FIELDS), stamp, hashlib.sha256(raw).hexdigest()))
        headers = {
            "Authorization": f"Bearer {self.keys.bearer}",
            **{f"X-Vision-{key.title()}": value for key, value in scope.items()},
            "X-Vision-Time": stamp,
            "X-Vision-Signature": hmac.digest(self.keys.signature, fields.encode(), "sha256").hex(),
        }
        if raw:
            headers["Content-Type"] = "application/json"
        base_url = self.base_url or f"http://127.0.0.1:{self.keys.port}"
        with httpx.Client(
            transport=self.transport, trust_env=False, follow_redirects=False,
            verify=self.tls_context or True,
            timeout=httpx.Timeout(2 if progress else 25, connect=2),
        ) as client:
            response = client.request(method, f"{base_url}{path}", headers=headers, content=raw)
        return response


def sha256_text(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class CitationReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation_id: str = Field(pattern=f"^{HEX_DIGEST}$")
    label: str = Field(min_length=1, max_length=150)
    title: str = Field(min_length=1, max_length=300)
    filename: str = Field(min_length=1, max_length=300)
    edition: str = Field(min_length=1, max_length=150)
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    section: str = Field(min_length=1, max_length=300)
    source_url: str = Field(strict=True, min_length=1, max_length=1000)
    chunk_index: int = Field(ge=0)
    source_generation: uuid.UUID
    source_revision: int = Field(ge=1)
    excerpt_sha256: str = Field(pattern=f"^{HEX_DIGEST}$")
    authors: str | None = Field(strict=True, min_length=1, max_length=500)
    license_url: str | None = Field(strict=True, min_length=1, max_length=1000)
    upstream_version: str | None = Field(strict=True, min_length=1, max_length=150)

    @field_validator("authors", "upstream_version")
    @classmethod
    def validate_attribution(cls, value):
        if value is not None and (not value.strip() or any(ord(char) < 32 for char in value)):
            raise ValueError("Attribution must contain printable text")
        return value

    @field_validator("source_url", "license_url")
    @classmethod
    def validate_https(cls, value):
        if value is None:
            return value
        url = urlsplit(value)
        if (not value.startswith("https://") or not url.hostname or url.username is not None
                or url.password is not None or any(char.isspace() or char == "\\" or ord(char) < 32 for char in value)):
            raise ValueError("Citation links must use HTTPS without credentials")
        # Preserve the exact signed URL, including its spelling and trailing slash.
        return value

    def proof(self):
        return self.model_dump(mode="json", include=set(CitationReceipt.model_fields))

    def valid_for(self, operation):
        fields = self.proof()
        citation_id = fields.pop("citation_id")
        canonical = json.dumps([str(operation), fields], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return self.page_end >= self.page_start and hmac.compare_digest(citation_id, sha256_text(canonical))

    def public(self, index):
        pages = str(self.page_start) if self.page_start == self.page_end else f"{self.page_start}–{self.page_end}"
        return {
            "id": self.citation_id, "display_id": str(index), "title": self.title, "version": self.edition,
            "location": f"第 {pages} 页 · {self.section}", "url": self.source_url,
            "authors": self.authors, "license_url": self.license_url, "upstream_version": self.upstream_version,
        }


class OperationReceipt(BaseModel):
    operation_id: uuid.UUID
    parent_operation_id: uuid.UUID | None
    state: Literal["unknown", "complete", "failed"]
    retrieval_status: Literal["pending", "hit", "no_hit"]
    retrieval_run_id: uuid.UUID | None
    retrieval_executed: bool
    retrieval_source: Literal["milvus", "parent_recheck", "empty_scope"] | None
    provider_admissions: Literal[0, 1]
    response: str | None = Field(min_length=1, max_length=6000)
    citations: list[CitationReceipt] = Field(max_length=12)
    answer_sha256: str | None = Field(default=None, pattern=f"^{HEX_DIGEST}$")
    error_code: str | None = None


class ProgressSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seq: int = Field(strict=True, ge=1, le=12)
    text: str = Field(strict=True, min_length=1, max_length=2000)
    citation_refs: list[Annotated[str, Field(pattern=f"^{HEX_DIGEST}$")]] = Field(min_length=1, max_length=12)


class OperationProgress(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation_id: uuid.UUID
    parent_operation_id: uuid.UUID | None
    state: Literal["pending", "complete", "failed"]
    segments: list[ProgressSegment] = Field(max_length=12)


def progress_preview(client, binding, operation, *, after_seq=None):
    upstream = outbound_operation(binding, operation)
    waited = after_seq is not None
    try:
        response = client.request(binding["scope"], upstream, progress=True, after_seq=after_seq)
        if waited and response.status_code == 404:
            waited = False
            response = client.request(binding["scope"], upstream, progress=True)
    except httpx.TransportError:
        return None
    if response.status_code in (403, 409):
        raise HTTPException(response.status_code, "本轮知识权限或资料已变化")
    if response.status_code != 200:
        return None
    if (len(response.content) > 65536 or
            response.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json"):
        return None
    try:
        progress = OperationProgress.model_validate_json(response.content)
        output = "\n\n".join(part.text for part in progress.segments)
        if (str(progress.operation_id) != str(upstream)
                or (str(progress.parent_operation_id) if progress.parent_operation_id else None)
                != binding["payload"].get("parent_operation_id")
                or [part.seq for part in progress.segments] != list(range(1, len(progress.segments) + 1))
                or len(output) > 6000 or (after_seq is not None and progress.state == "pending"
                                         and len(progress.segments) < after_seq)
                or any(not part.text.strip() or any(ord(char) < 32 and char not in "\n\t" for char in part.text)
                       for part in progress.segments)):
            return None
        return progress.state, output if progress.state == "pending" else "", len(progress.segments), waited
    except ValueError:
        return None


class CitationSource(CitationReceipt):
    operation_id: uuid.UUID
    excerpt: str = Field(min_length=1, max_length=7000)


@dataclass(frozen=True)
class Outcome:
    answer: dict
    proof: dict


def approval_digest(payload, *, parent_digest=None):
    from .research_generation import payload_digest

    approved = {key: value for key, value in payload.items() if key not in ("operation_id", "parent_operation_id")}
    if parent_digest is not None:
        approved["parent_digest"] = parent_digest
    return payload_digest(approved)


def scoped_client(services, owner, run):
    client = services.vision_knowledge if services and services.five_label_for(owner, run) else None
    return client if client and (services.private_learning_only or owner in client.keys.owners) else None


def prepare(conn, services, owner, record, run, body, operation, question, labels, parent):
    client = scoped_client(services, owner, run)
    if not client:
        raise HTTPException(403, "本轮没有知识增强许可")
    scope = client.scope(owner, record, run, body)
    private_learning = services.private_learning_only
    remote_id = client.opaque_operation(scope, operation) if private_learning else operation
    payload = {"operation_id": str(remote_id), "question": question}
    if labels:
        payload["labels"] = labels
    parent_digest = None
    if parent is not None:
        previous = previous_binding(conn, owner, run, body, parent, scope)
        if not previous or not services.grants.permits(str(owner), str(run), "knowledge", "revisit"):
            raise HTTPException(409, "续问需绑定当前正文和许可下的知识轮次")
        if private_learning and not previous.get("opaque_operation"):
            raise HTTPException(409, "请从当前方式重新开始知识追问")
        parent_digest = approval_digest(previous["payload"], parent_digest=previous["parent_digest"])
        payload["parent_operation_id"] = previous["payload"]["operation_id"] if private_learning else str(parent)
    return {
        "scope": scope, "payload": payload, "parent_digest": parent_digest, "dispatched": False,
        **({"opaque_operation": True, "local_parent_operation_id": str(parent) if parent else None}
           if private_learning else {}),
    }


def previous_binding(conn, owner, run, body, operation, scope):
    previous = conn.execute(text("""
        SELECT generation->'vision_knowledge' FROM vision_followup_turns
        WHERE owner_id=:owner AND run_id=:run AND body_key=:body AND operation_id=:operation
          AND status='succeeded' AND answer->>'zero_hits'='false' AND NOT deleted AND superseded_by IS NULL
    """), {"owner": owner, "run": run, "body": body, "operation": operation}).scalar_one_or_none()
    if previous and previous["scope"] == scope and previous["dispatched"]:
        return previous
    return None


def approved_parent(conn, owner, run, body, operation, scope):
    previous = previous_binding(conn, owner, run, body, operation, scope)
    return approval_digest(previous["payload"], parent_digest=previous["parent_digest"]) if previous else None


def outbound_operation(binding, local_operation):
    return uuid.UUID(binding["payload"]["operation_id"]) if binding.get("opaque_operation") else local_operation


def remote_result(client, binding, operation, *, submit=False, allow_missing_receipt=False):
    local_operation = operation
    operation = outbound_operation(binding, operation)
    try:
        response = client.request(binding["scope"], operation, payload=binding["payload"] if submit else None)
    except httpx.TransportError:
        return None, None
    if response.status_code == 403:
        if not submit:
            raise HTTPException(403, "本轮知识权限已撤销")
        return None, "not_authorized"
    if response.status_code == 409:
        return None, "source_changed"
    if response.status_code == 422 and submit:
        return None, "provider_error"
    if not submit and allow_missing_receipt and response.status_code == 404:
        expected_operation = (
            client.opaque_operation(binding["scope"], local_operation)
            if binding.get("opaque_operation") else local_operation
        )
        media_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if media_type == "application/json" and binding["payload"].get("operation_id") == str(expected_operation):
            try:
                if response.json() == {"detail": {"code": "OPERATION_NOT_FOUND"}}:
                    return None, "receipt_not_found"
            except ValueError:
                pass
    if response.status_code not in (200, 202):
        return None, None
    try:
        receipt = OperationReceipt.model_validate_json(response.content)
        parent = binding["payload"].get("parent_operation_id")
        if receipt.operation_id != operation or (str(receipt.parent_operation_id) if receipt.parent_operation_id else None) != parent:
            raise ValueError
        if receipt.state == "unknown":
            return None, "receipt_pending"
        if receipt.state == "failed":
            return None, "invalid_output" if receipt.error_code == "INVALID_ANSWER_STRUCTURE" else "provider_error"
        ids = [item.citation_id for item in receipt.citations]
        valid_response = bool(receipt.response and receipt.response.strip())
        valid_hit = (
            receipt.retrieval_status == "hit" and ids and receipt.provider_admissions == 1
            and receipt.answer_sha256 == sha256_text(receipt.response or "")
            and all(item.valid_for(operation) for item in receipt.citations)
        )
        valid_empty = receipt.retrieval_status == "no_hit" and not ids and receipt.provider_admissions == 0
        expected_source = "parent_recheck" if parent else "milvus"
        valid_source = (
            receipt.retrieval_source == expected_source
            or (not parent and valid_empty and receipt.retrieval_source == "empty_scope")
        )
        if not (valid_response and valid_source and receipt.retrieval_run_id
                and receipt.retrieval_executed == (receipt.retrieval_source == "milvus")
                and len(set(ids)) == len(ids) and (valid_hit or valid_empty)):
            raise ValueError
    except (ValidationError, ValueError):
        # A malformed POST reply may still follow a completed upstream operation.
        return (None, None) if submit else (None, "invalid_output")
    shown = receipt.response
    sources = list(enumerate(receipt.citations, 1))
    threshold = mass_size_requested(binding.get("public_intent") or binding["payload"].get("question", ""))
    if threshold and receipt.retrieval_status == "no_hit":
        shown = "本轮获准资料缺少可引用的尺寸界限。"
    elif threshold:
        shown = validated_size_text(receipt.response or "")
        if shown is None:
            return None, "invalid_output"
        sources = [
            (index, source) for index, source in sources
            if source.label == "E5" and source.source_url == MASS_SIZE["source"]["url"]
        ]
        try:
            sources = [(index, source) for index, source in sources if (
                re.search(r"\bmeasuring\s*>\s*3\s*cm\b", unicodedata.normalize(
                    "NFKC", resolve_citation(client, binding, operation, source.public(index), source.proof())["excerpt"],
                ), re.IGNORECASE)
            )]
        except HTTPException as exc:
            if exc.status_code == 403 and not submit:
                raise
            return None, {403: "not_authorized", 404: "invalid_output", 409: "source_changed"}.get(exc.status_code)
        if not sources:
            return None, "invalid_output"
    local_answer = {}
    question = binding["payload"].get("question", "")
    asked = binding.get("public_intent") or question
    if asked == PNEUMOTHORAX_MECHANISM and SYMPTOM_WORDS.search(question):
        # The signed receipt covers both symptoms and mechanism. A legacy
        # one-topic fallback would discard part of that answer or gap.
        asked = None
    if asked == PNEUMOTHORAX_MECHANISM and receipt.retrieval_status == "no_hit":
        shown = "本轮获准知识资料没有解释气胸为什么可能导致气短。"
    if asked == PNEUMOTHORAX_MECHANISM and receipt.retrieval_status == "hit":
        verified = []
        try:
            for index, item in sources:
                if item.label != "E4":
                    continue
                passage = resolve_citation(client, binding, operation, item.public(index), item.proof())["excerpt"]
                if re.search(r"collapse|compress|压迫|萎陷|肺扩张", passage, re.IGNORECASE):
                    verified.append(item)
        except HTTPException as exc:
            if exc.status_code == 403 and not submit:
                raise
            return None, {403: "not_authorized", 404: "invalid_output", 409: "source_changed"}.get(exc.status_code)
        if not verified or not re.search(r"肺.{0,10}(?:扩张|受压|萎陷|塌陷)", shown or ""):
            return None, "invalid_output"
    if asked == PNEUMOTHORAX_SYMPTOMS and receipt.retrieval_status == "no_hit":
        local_answer = pneumothorax_symptoms()
        shown = "知识库未找到本轮的症状资料。以下来自 Vision 本机的 NHLBI 资料。\n" + local_answer["text"]
    return Outcome(
        answer={
            **local_answer, "text": shown, "references": local_answer.get("references", []),
            "literature": [item.public(index) for index, item in sources],
            "evidence": [], "zero_hits": receipt.retrieval_status == "no_hit",
        },
        proof=receipt.model_dump(mode="json", exclude={"response"}),
    ), None


def validated_size_text(response):
    text = unicodedata.normalize("NFKC", response)
    number = r"\d+(?:\.\d+)?"
    units = r"厘米|毫米|cm\b|mm\b"
    measurement = rf"(?P<value>{number})\s*(?P<unit>{units})"
    amount = rf"(?:{number}\s*(?:{units})|三厘米|三十毫米)"
    with_conversion = rf"{amount}(?:\s*\(\s*(?:即\s*)?{amount}\s*\))?"
    if (re.search(r"≥|≤|>=|<=|至少|不少于|等于|不大于|不超过|小于|少于", text)
            or re.search(rf"{with_conversion}\s*(?:(?:及其?|或)\s*)?以上", text, re.IGNORECASE)
            or re.search(rf"(?:未|没有|并非|不是)(?:大于|超过|>)\s*{measurement}", text, re.IGNORECASE)):
        return None
    comparisons = list(re.finditer(rf"(?:大于|超过|>)\s*{measurement}", text, re.IGNORECASE))
    if not comparisons or any(
        Decimal(match["value"]) != (3 if match["unit"].lower() in ("厘米", "cm") else 30)
        for match in comparisons
    ):
        return None
    return (
        "据本轮引用整理，肺部影像术语中的肿块尺寸界限是直径严格大于 30 mm（3 厘米）。"
        "恰好 30 mm 未达到该界限。"
    )


def recoverable_threshold(row, binding):
    payload = binding.get("payload", {})
    return (
        row["status"] == "failed" and row["error_code"] == "invalid_output" and row["answer"] is None
        and row.get("requested_mode") == "knowledge"
        and (row.get("generation") or {}).get("executed_mode") == "knowledge" and binding.get("dispatched") is True
        and payload.get("operation_id") == str(row["operation_id"])
        and payload.get("question") == row["question"] and mass_size_requested(row["question"])
        and payload.get("labels") == ["E5"] and bool(payload.get("parent_operation_id"))
        and bool(binding.get("parent_digest"))
    )


def require_recovery_parent(conn, owner, run, body, binding):
    try:
        parent = uuid.UUID(binding["payload"]["parent_operation_id"])
    except (ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(409, "原父轮配对无效") from exc
    if approved_parent(conn, owner, run, body, parent, binding["scope"]) != binding["parent_digest"]:
        raise HTTPException(409, "原父轮已变化或不再可用")


def recover_threshold(conn, row, outcome):
    if (outcome is None or outcome.proof.get("state") != "complete"
            or outcome.proof.get("retrieval_status") != "hit" or not outcome.answer.get("literature")):
        return
    conn.execute(text("""
        UPDATE vision_followup_turns
        SET status='succeeded', answer=CAST(:answer AS jsonb), error_code=NULL, finished_at=now(),
            generation=generation || jsonb_build_object(
                'receipt', CAST(:proof AS jsonb),
                'receipt_recovery', jsonb_build_object(
                    'original_error_code', error_code, 'original_finished_at', finished_at,
                    'recovered_at', now()
                )
            )
        WHERE id=:id AND operation_id=:operation AND status='failed' AND error_code='invalid_output'
          AND answer IS NULL AND finished_at=:finished AND NOT deleted AND superseded_by IS NULL
          AND generation=CAST(:generation AS jsonb)
    """), {
        "id": row["id"], "operation": row["operation_id"], "finished": row["finished_at"],
        "answer": json.dumps(outcome.answer), "proof": json.dumps(outcome.proof),
        "generation": json.dumps(row["generation"]),
    })


def resolve_citation(client, binding, operation, frozen, proof):
    operation = outbound_operation(binding, operation)
    try:
        response = client.request(binding["scope"], operation, citation=frozen["id"])
        if response.status_code in (403, 404, 409):
            raise HTTPException(response.status_code, "本轮原文不可用")
        if response.status_code != 200:
            raise HTTPException(503, "本轮原文暂不可用")
        source = CitationSource.model_validate_json(response.content)
        if (source.operation_id != operation or source.proof() != proof or not source.valid_for(operation)
                or not source.excerpt.strip() or source.excerpt_sha256 != sha256_text(source.excerpt)):
            raise HTTPException(409, "原文或资料版本已变化")
    except (httpx.TransportError, ValidationError) as exc:
        raise HTTPException(503, "本轮原文暂不可用") from exc
    return {**frozen, "excerpt": source.excerpt}


def record_receipt_state(conn, turn, generation, binding):
    conn.execute(text("""
        UPDATE vision_followup_turns SET generation=CAST(:updated AS jsonb)
        WHERE id=:turn AND status='pending' AND NOT deleted AND superseded_by IS NULL
          AND (generation=CAST(:generation AS jsonb) OR (:accepted AND
               (generation #- '{vision_knowledge,uncertain}' #- '{vision_knowledge,receipt_recheck_at}'
                #- '{vision_knowledge,receipt_accepted}') =
               (CAST(:generation AS jsonb) #- '{vision_knowledge,uncertain}' #- '{vision_knowledge,receipt_recheck_at}'
                #- '{vision_knowledge,receipt_accepted}')))
    """), {"turn": turn, "updated": json.dumps(generation | {MARKER: binding}),
           "generation": json.dumps(generation), "accepted": bool(binding.get("receipt_accepted"))})


def settle_receipt(conn, turn, generation, outcome, error):
    binding = generation[MARKER]
    if error == "receipt_pending":
        updated = binding | {"uncertain": False, "receipt_accepted": True}
        updated.pop("receipt_recheck_at", None)
        if updated != binding:
            record_receipt_state(conn, turn, generation, updated)
        return
    if outcome is None and error in (None, "receipt_not_found"):
        deadline = binding.get("receipt_recheck_at")
        now = datetime.now(UTC)
        if error == "receipt_not_found" and "receipt_recheck_at" not in binding:
            record_receipt_state(conn, turn, generation, binding | {
                "receipt_recheck_at": (now + RECEIPT_RECHECK_WINDOW).isoformat(),
            })
        elif deadline and now >= datetime.fromisoformat(deadline):
            # A closed automatic window still permits readback of the original operation.
            record_receipt_state(conn, turn, generation, binding | {"receipt_recheck_at": None})
        return
    settle(conn, turn, generation, outcome, error)


def settle(conn, turn, generation, outcome, error):
    if outcome is None and error is None:
        return
    conn.execute(text("""
        UPDATE vision_followup_turns
        SET status=:status, answer=CAST(:answer AS jsonb), error_code=:error, finished_at=now(),
            generation=CAST(:final AS jsonb)
        WHERE id=:turn AND status='pending' AND NOT deleted AND superseded_by IS NULL
          AND (generation #- '{vision_knowledge,uncertain}' #- '{vision_knowledge,receipt_recheck_at}'
               #- '{vision_knowledge,receipt_accepted}') =
              (CAST(:generation AS jsonb) #- '{vision_knowledge,uncertain}' #- '{vision_knowledge,receipt_recheck_at}'
               #- '{vision_knowledge,receipt_accepted}')
    """), {
        "turn": turn, "status": "succeeded" if outcome else "failed",
        "answer": json.dumps(outcome.answer) if outcome else None, "error": error,
        "generation": json.dumps(generation),
        "final": json.dumps(generation | {"receipt": outcome.proof} if outcome else generation),
    })


def dispatch(engine, owner, run, turn, body, operation, generation, services, still_bound, submission_bound=None):
    client = scoped_client(services, owner, run)
    binding = dict(generation[MARKER])
    with engine.begin() as conn:
        # Serialize duplicate background starters across application workers.
        row = conn.execute(text("""
            SELECT generation FROM vision_followup_turns
            WHERE id=:turn AND status='pending' FOR UPDATE
        """), {"turn": turn}).scalar_one_or_none()
        if row != generation:
            return
        if services.private_learning_only and generation.get("learning_policy") != "public-sample-v1":
            settle(conn, turn, generation, None, "not_authorized")
            return
        if not client or not still_bound(conn, binding, client):
            settle(conn, turn, generation, None, "source_changed")
            return
        if submission_bound is not None and not submission_bound(conn, binding, client):
            settle(conn, turn, generation, None, "not_authorized")
            return
        parent = (binding.get("local_parent_operation_id") if binding.get("opaque_operation")
                  else binding["payload"].get("parent_operation_id"))
        if parent and (
            approved_parent(conn, owner, run, body, uuid.UUID(parent), binding["scope"]) != binding["parent_digest"]
        ):
            settle(conn, turn, generation, None, "source_changed")
            return
        if (not services.grants.permits(str(owner), str(run), "knowledge", "revisit")
                or not services.grants.permits(
                    str(owner), str(run), "knowledge", "followup",
                    approval_digest(binding["payload"], parent_digest=binding["parent_digest"]), consume=True,
                )):
            settle(conn, turn, generation, None, "not_authorized")
            return
        binding = {**binding, "dispatched": True}
        generation = {
            **generation, MARKER: binding,
            "origin": "isolated" if client.transport is not None else "external", "executed_mode": "knowledge",
        }
        conn.execute(text("""
            UPDATE vision_followup_turns SET generation=CAST(:generation AS jsonb)
            WHERE id=:turn AND body_key=:body
        """), {"turn": turn, "body": body, "generation": json.dumps(generation)})
    outcome, error = remote_result(client, binding, operation, submit=True)
    with engine.begin() as conn:
        if ((outcome is not None or error is not None) and still_bound(conn, binding, client)
                and services.grants.permits(str(owner), str(run), "knowledge", "revisit")):
            settle_receipt(conn, turn, generation, outcome, error)
        else:
            record_receipt_state(conn, turn, generation, generation[MARKER] | {"uncertain": True})
