"""Resolve authorized successful sources into durable immutable summary snapshots."""

import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .daily_knowledge_access import source_readable, summary_readable
from .followup_knowledge import FOLLOWUP_KNOWLEDGE_IDS
from .followups import context
from .identity import current, require_origin
from .knowledge import KnowledgeError, load_entry
from .knowledge_library import resolve_entry
from .knowledge_questions import summary_answer
from .knowledge_retrieval import SOURCES, retrieve_by_label
from .review_drafts import canonical, digest, is_current_run, owned_record
from .run_contract import LABELS

router = APIRouter(prefix="/api")


class SourceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str
    base: str
    body_key: str | None = None
    turn_id: uuid.UUID | None = None
    reference: str | None = None
    catalog_sha256: str | None = None
    display_sha256: str | None = None
    knowledge_mode: str | None = None
    knowledge_origin: Literal["study", "library"] | None = None


class PersonalRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str
    kind: Literal["personal"]
    run_id: str
    author: Literal["reviewer"]
    text: str = Field(min_length=1, max_length=8192)


def validate_summary(conn, owner, run_id, values, services=None):
    if not isinstance(values, list) or len(values) > 100:
        raise HTTPException(422, "摘要清单无效")
    seen = set()
    for value in values:
        if not isinstance(value, dict):
            raise HTTPException(422, "摘要来源无效")
        try:
            source_id = uuid.UUID(value.get("id", ""))
        except (ValueError, TypeError, AttributeError) as exc:
            raise HTTPException(422, "摘要来源无效") from exc
        if source_id in seen:
            raise HTTPException(422, "摘要来源重复")
        seen.add(source_id)
        if value.get("kind") == "personal":
            try:
                record = PersonalRecord.model_validate(value)
            except ValidationError as exc:
                raise HTTPException(422, "个人记录无效") from exc
            if record.run_id != str(run_id) or not record.text.strip():
                raise HTTPException(422, "个人记录与当前运行不一致")
            continue
        row = conn.execute(
            text(
                "SELECT snapshot FROM vision_summary_sources WHERE id=:id AND owner_id=:owner AND run_id=:run"
            ),
            {"id": source_id, "owner": owner, "run": run_id},
        ).scalar_one_or_none()
        if row is None or canonical(row) != canonical(value):
            raise HTTPException(422, "摘要来源不可用或已改变")
    if not summary_readable(conn, services, owner, values):
        raise HTTPException(404, "摘要来源不可用或已撤权")
    return values


@router.post("/research-runs/{run_id}/summary-sources")
def resolve_source(run_id: uuid.UUID, body: SourceRequest, request: Request):
    require_origin(request)
    user = current(request)
    if body.kind not in {"answer", "knowledge", "knowledge_answer"}:
        raise HTTPException(422, "摘要来源类型无效")
    try:
        with request.app.state.engine.begin() as conn:
            scope = context(conn, run_id, user["id"], body.base)
            if body.body_key is not None and body.body_key != scope["key"]:
                raise HTTPException(409, "正文已变化，请重新选择来源")
            if body.turn_id and not source_readable(conn, request.app.state.generation_services, user["id"], body.turn_id):
                raise HTTPException(404, "摘要来源不可用或已撤权")
            if body.kind == "knowledge_answer":
                if (
                    body.base != "machine" or not body.body_key or not body.turn_id or not body.knowledge_origin
                    or body.reference or body.catalog_sha256 or body.display_sha256 or body.knowledge_mode
                ):
                    raise HTTPException(422, "知识回答或目标正文无效")
                snapshot = summary_answer(conn, user["id"], run_id, scope, body.turn_id, body.knowledge_origin)
            elif body.knowledge_origin is not None:
                raise HTTPException(422, "摘要来源无效")
            elif body.kind == "answer":
                if not body.turn_id or body.reference or body.catalog_sha256 or body.display_sha256 or body.knowledge_mode:
                    raise HTTPException(422, "摘要来源无效")
                row = (
                    conn.execute(
                        text(
                            "SELECT id,answer FROM vision_followup_turns WHERE id=:turn AND owner_id=:owner AND run_id=:run AND body_key=:key AND status='succeeded' AND NOT deleted AND superseded_by IS NULL"
                        ),
                        {
                            "turn": body.turn_id,
                            "owner": user["id"],
                            "run": run_id,
                            "key": scope["key"],
                        },
                    )
                    .mappings()
                    .first()
                )
                if (
                    not row
                    or not isinstance(row["answer"], dict)
                    or not row["answer"].get("text")
                ):
                    raise HTTPException(404, "成功回答不存在或无权访问")
                answer = row["answer"]
                if not isinstance(answer.get("text"), str) or not answer["text"].strip() or "超出" in answer["text"]:
                    raise HTTPException(422, "无可靠内容的回答不能加入摘要")
                refs = answer.get("references", [])
                ks = answer.get("knowledge_refs", [])
                if not isinstance(refs, list) or not refs or any(not isinstance(r, str) or r not in {f"{prefix}{i}" for prefix in ("E", "K") for i in range(1, 6)} for r in refs) or not isinstance(ks, list):
                    raise HTTPException(422, "无可靠引用的回答不能加入摘要")
                evidence = [x for x in scope["evidence"] if x["reference"] in refs]
                if any(
                    r.startswith("E") and r not in {e["reference"] for e in evidence}
                    for r in refs
                ) or any(
                    r.startswith("K") and r not in {k.get("reference") for k in ks}
                    for r in refs
                ):
                    raise HTTPException(422, "回答引用不可用")
                snapshot = {
                    "kind": "answer",
                    "run_id": str(run_id),
                    "body_key": scope["key"],
                    "body_label": scope["label"],
                    "turn_id": str(body.turn_id),
                    "text": answer["text"],
                    "references": refs,
                    "evidence": evidence,
                    "knowledge_refs": ks,
                }
            else:
                if body.knowledge_mode == "library":
                    if (body.turn_id or not body.reference or not body.display_sha256 or body.catalog_sha256
                        or not body.body_key):
                        raise HTTPException(422, "知识库版本或目标正文无效")
                    owner = user["id"]
                    if not is_current_run(conn,run_id,owned_record(conn,run_id,owner),owner):
                        raise HTTPException(409, "请在记录的当前运行添加摘要")
                    registered = resolve_entry(conn, owner, body.reference, body.display_sha256)
                    entry = {key: value for key, value in registered.items() if key not in {"version", "corpus_version"}}
                    ks = [{
                        "reference": body.reference, "corpus_version": registered["corpus_version"],
                        "catalog_sha256": registered["version"], "entry": entry,
                    }]
                    result = {
                        "text": "通用知识：" + entry["concept"]["text"] + entry["limitation"],
                        "references": [body.reference],
                    }
                elif body.turn_id:
                    if body.reference not in FOLLOWUP_KNOWLEDGE_IDS or body.catalog_sha256 or body.display_sha256 or body.knowledge_mode:
                        raise HTTPException(422, "知识来源无效")
                    answer = conn.execute(text("SELECT answer FROM vision_followup_turns WHERE id=:turn AND owner_id=:owner AND run_id=:run AND body_key=:key AND status='succeeded' AND NOT deleted AND superseded_by IS NULL"), {"turn":body.turn_id,"owner":user["id"],"run":run_id,"key":scope["key"]}).scalar_one_or_none()
                    ks = [x for x in answer.get("knowledge_refs", []) if isinstance(x, dict) and x.get("reference") == body.reference] if isinstance(answer, dict) and body.reference in answer.get("references", []) else []
                    if len(ks) != 1:
                        raise HTTPException(404, "知识快照不可用或无权访问")
                    entry = ks[0].get("entry", {})
                    if not entry.get("concept", {}).get("text") or not entry.get("excerpt", {}).get("text") or not entry.get("source", {}).get("url") or not entry.get("license", {}).get("url"):
                        raise HTTPException(404, "知识快照不完整")
                    result = {"text":"通用知识：" + entry.get("concept", {}).get("text", "") + entry.get("limitation", ""), "references":[body.reference]}
                else:
                    if body.reference not in {f"E{i}" for i in range(1, 6)} or not body.display_sha256 or body.catalog_sha256 or body.knowledge_mode not in {"catalog", "local"}:
                        raise HTTPException(422, "知识来源无效")
                    ref = body.reference
                    try:
                        if body.knowledge_mode == "catalog":
                            visible = {"reference": ref, **load_entry(ref)}
                            if visible["url"] != SOURCES[ref][1] or visible["label"] != LABELS[int(ref[1:]) - 1]:
                                raise ValueError("unrecognized source")
                            source = {key: visible[key] for key in ("title", "organization", "version", "location", "url")}
                            entry = {"label": visible["label"], "concept": {"text": visible["concept"]}, "limitation": visible["limitation"], "excerpt": {"text": visible["excerpt"]}, "source": source, "license": {"name": SOURCES[ref][2], "url": SOURCES[ref][3]}}
                            version = "vision-direct-catalog"
                        else:
                            found = retrieve_by_label(LABELS[int(ref[1:]) - 1])
                            if found["status"] != "matched" or len(found["entries"]) != 1:
                                raise ValueError("knowledge unavailable")
                            entry = found["entries"][0]
                            visible = {"reference": ref, "label": entry["label"], "concept": entry["concept"]["text"], "limitation": entry["limitation"], "excerpt": entry["excerpt"]["text"], **entry["source"]}
                            version = found["corpus_version"]
                        if digest(visible) != body.display_sha256:
                            raise HTTPException(409, "知识版本已变化，请重新确认")
                    except (KnowledgeError, ValueError, KeyError, TypeError) as exc:
                        raise HTTPException(404, "知识内容不可用") from exc
                    kref = SOURCES[ref][0]
                    ks = [{"reference":kref, "corpus_version":version, "catalog_sha256":body.display_sha256, "entry":entry}]
                    result = {"text":"通用知识：" + visible["concept"] + visible["limitation"], "references":[kref]}
                if len(ks) != 1:
                    raise HTTPException(404, "知识内容不可用")
                snapshot = {
                    "kind": "knowledge",
                    "run_id": str(run_id),
                    "body_key": scope["key"],
                    "body_label": scope["label"],
                    **({"turn_id":str(body.turn_id)} if body.turn_id else {}),
                    "text": result["text"],
                    "references": result["references"],
                    "evidence": [],
                    "knowledge_refs": ks,
                }
            fingerprint = digest(snapshot)
            source_id = uuid.uuid4()
            full = {"id": str(source_id), **snapshot}
            inserted = conn.execute(
                text(
                    "INSERT INTO vision_summary_sources(id,owner_id,run_id,fingerprint,snapshot) VALUES(:id,:owner,:run,:fingerprint,CAST(:snapshot AS jsonb)) ON CONFLICT(owner_id,run_id,fingerprint) DO NOTHING RETURNING snapshot"
                ),
                {
                    "id": source_id,
                    "owner": user["id"],
                    "run": run_id,
                    "fingerprint": fingerprint,
                    "snapshot": canonical(full),
                },
            ).scalar_one_or_none()
            if inserted is None:
                inserted = conn.execute(
                    text(
                        "SELECT snapshot FROM vision_summary_sources WHERE owner_id=:owner AND run_id=:run AND fingerprint=:fingerprint"
                    ),
                    {"owner": user["id"], "run": run_id, "fingerprint": fingerprint},
                ).scalar_one()
            return {"source": inserted}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "摘要来源暂不可用") from exc
