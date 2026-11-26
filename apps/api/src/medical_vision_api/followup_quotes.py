"""Verify a selection against an owned body or answer before freezing it."""

import hashlib
import uuid
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from .daily_knowledge_access import source_readable
from .review_drafts import owned_record


class Quote(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    run_id: str = Field(max_length=36)
    base: str = Field(min_length=1, max_length=100)
    kind: Literal["body", "answer"]
    reference: str = Field(max_length=36)
    body_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    start: int = Field(ge=0, le=8192)
    end: int = Field(ge=1, le=8192)
    text: str = Field(min_length=1, max_length=500)


def body_label(key, revision_number=None):
    if key.startswith("revision:"):
        return f"已保存版本 v{revision_number}" if revision_number else "已保存版本"
    if key.startswith("draft:"):
        return f"同步草稿 · #{key.split(':', 2)[1]}"
    return "机器原稿"


def scope_base(key):
    if key.startswith("revision:"):
        return key.split(":")[1]
    return key if key.startswith("draft:") else "machine"


def public_quotes(quotes):
    return [{key: value for key, value in quote.items() if key != "body"} for quote in quotes]


def freeze_quotes(conn, owner, record, quotes, context, services=None):
    frozen = []
    for quote in quotes:
        try:
            run_id = uuid.UUID(quote.run_id)
        except ValueError:
            raise HTTPException(422, "引用运行无效") from None
        if owned_record(conn, run_id, owner) != record:
            raise HTTPException(404, "引用来源不存在或无权访问")
        if quote.kind == "body":
            scope = context(conn, run_id, owner, quote.base)
            body = scope.get("body_texts", {}).get(quote.reference)
            key, label = scope["key"], scope["label"]
        else:
            try:
                turn_id = uuid.UUID(quote.reference)
            except ValueError:
                raise HTTPException(422, "引用回答无效") from None
            row = conn.execute(text("""
                WITH answers AS (
                    SELECT body_key,answer FROM vision_followup_turns
                    WHERE id=:id AND owner_id=:owner AND run_id=:run AND status='succeeded' AND NOT deleted
                    UNION ALL
                    SELECT body_key,response FROM vision_grounded_followups
                    WHERE id=:id AND owner_id=:owner AND run_id=:run AND status='approved'
                    UNION ALL
                    SELECT body_key,response FROM vision_grounded_recovery_deliveries
                    WHERE id=:id AND owner_id=:owner AND run_id=:run AND status='approved'
                    UNION ALL
                    SELECT body_key,response FROM vision_grounded_diagnostic_deliveries
                    WHERE id=:id AND owner_id=:owner AND run_id=:run AND status='approved'
                )
                SELECT a.body_key, a.answer->>'text' AS body, v.number FROM answers a
                LEFT JOIN vision_revisions v ON v.run_id=:run AND v.owner_id=:owner
                  AND v.id::text=split_part(a.body_key, ':', 2)
            """), {"id": turn_id, "owner": owner, "run": run_id}).mappings().first()
            if (not row or scope_base(row["body_key"]) != quote.base
                    or not source_readable(conn, services, owner, turn_id)):
                raise HTTPException(404, "引用来源不存在或无权访问")
            body, key = row["body"], row["body_key"]
            label = body_label(key, row["number"])
        if (
            not isinstance(body, str)
            or len(body) > 8192
            or quote.end <= quote.start
            or not quote.text.strip()
            or body[quote.start:quote.end] != quote.text
            or hashlib.sha256(body.encode()).hexdigest() != quote.body_sha256
        ):
            raise HTTPException(409, "所选文字与已保存正文不一致")
        value = {
            **quote.model_dump(), "run_id": str(run_id), "record_id": str(record),
            "body_key": key, "label": label, "body": body,
        }
        if value not in frozen:
            frozen.append(value)
    return frozen
