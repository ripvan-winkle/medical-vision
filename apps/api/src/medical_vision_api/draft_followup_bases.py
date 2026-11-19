"""Stable scopes for questions against explicitly selected, synchronized drafts."""

import re

from fastapi import HTTPException
from sqlalchemy import text

from .review_drafts import canonical, is_current_run, owned_base
from .revisions import serialize_snapshot, source_snapshot

DRAFT_KEY = re.compile(r"draft:([1-9][0-9]{0,18}):[0-9a-f]{64}")


def active_draft(conn, run_id, owner):
    return conn.execute(
        text("""
            SELECT revision,base_token,content FROM vision_review_drafts
            WHERE run_id=:run AND owner_id=:owner AND expires_at>now() FOR SHARE
        """),
        {"run": run_id, "owner": owner},
    ).mappings().first()


def draft_key(draft):
    return f"draft:{draft['revision']}:{draft['base_token']}"


def choices(conn, run_id, owner, record):
    draft = active_draft(conn, run_id, owner)
    active = draft_key(draft) if draft and is_current_run(conn, run_id, record, owner) else None
    history = conn.execute(text("""
        SELECT body_key,revision FROM vision_followup_draft_bases
        WHERE run_id=:run AND owner_id=:owner ORDER BY revision DESC
    """), {"run": run_id, "owner": owner}).all()
    return {
        "current": {"key": active, "revision": draft["revision"]} if active else None,
        "history": [{"key": key, "revision": rev} for key, rev in history if key != active],
    }


def resolve(conn, run_id, owner, record, base):
    match = DRAFT_KEY.fullmatch(base)
    if not match:
        raise HTTPException(422, "草稿正文身份无效")
    stored = conn.execute(text("""
        SELECT snapshot FROM vision_followup_draft_bases
        WHERE run_id=:run AND owner_id=:owner AND body_key=:key
    """), {"run":run_id,"owner":owner,"key":base}).scalar_one_or_none()
    draft = active_draft(conn, run_id, owner)
    current = bool(draft and draft_key(draft) == base and is_current_run(conn, run_id, record, owner))
    if not current and not stored:
        raise HTTPException(404, "已同步草稿不可用或已变化")
    if stored:
        if current:
            try:
                _, source = owned_base(conn, run_id, owner)
                current = draft["base_token"] == source
            except HTTPException:
                current = False
        return {**stored, "read_only": not current}
    _, source = owned_base(conn, run_id, owner)
    if draft["base_token"] != source:
        raise HTTPException(409, "草稿与本次运行依据已变化")
    snapshot = serialize_snapshot(source_snapshot(conn, run_id))
    originals = {x["reference"]: x["text"] for x in snapshot["explanation"]["items"]}
    items = draft["content"]["items"]
    return {
        "key": base,
        "label": f"同步草稿 · #{match[1]}",
        "source_snapshot": snapshot,
        "body_texts": {
            reference: items.get(reference, {}).get("text")
            if isinstance(items.get(reference, {}).get("text"), str) else value
            for reference,value in originals.items()
        },
        "read_only": False,
    }


def freeze(conn, run_id, owner, base, scope):
    conn.execute(text("""
        INSERT INTO vision_followup_draft_bases(owner_id,run_id,body_key,revision,snapshot)
        VALUES(:owner,:run,:key,:revision,CAST(:snapshot AS jsonb)) ON CONFLICT DO NOTHING
    """), {"owner":owner,"run":run_id,"key":base,"revision":int(base.split(":")[1]),
           "snapshot":canonical({k: scope[k] for k in ("key", "label", "source_snapshot", "body_texts")})})
