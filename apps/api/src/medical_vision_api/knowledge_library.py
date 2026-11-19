"""Versioned local source library. Content is rendered as text and never fetched."""

import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .identity import current, require_origin
from .knowledge_retrieval import CORPUS_VERSION, retrieve_by_label
from .review_drafts import canonical, digest
from .run_contract import LABELS

router = APIRouter(prefix="/api/knowledge-library")
ENTRY_ID = re.compile(r"K[1-9][0-9]{0,8}")
VERSION = re.compile(r"[0-9a-f]{64}")
ALIASES = {
    "K1": "atelectasis", "K2": "cardiomegaly",
    "K3": "effusion 胸腔积液", "K4": "pneumothorax", "K5": "mass",
}


def packaged_entries():
    for label in LABELS:
        found = retrieve_by_label(label)
        if found["status"] == "read_failed":
            raise HTTPException(503, "知识目录读取失败")
        for entry in found["entries"]:
            yield {**entry, "corpus_version": CORPUS_VERSION}


def public_entry(entry):
    return {**entry, "version": digest(entry)}


def resolve_entry(conn, owner, knowledge_id, version):
    if not ENTRY_ID.fullmatch(knowledge_id) or not VERSION.fullmatch(version):
        raise HTTPException(404, "知识版本不存在")
    params = {"owner": owner, "id": knowledge_id, "version": version}
    for table, scope in (
        ("vision_library_versions", ""),
        ("vision_library_readings", " AND owner_id=:owner"),
    ):
        stored = conn.execute(
            text(f"SELECT entry FROM {table} WHERE knowledge_id=:id AND version=:version{scope}"),
            params,
        ).scalar_one_or_none()
        if stored and digest(stored) == version:
            return public_entry(stored)
    for entry in packaged_entries():
        if entry["knowledge_id"] == knowledge_id and digest(entry) == version:
            return public_entry(entry)
    raise HTTPException(404, "知识版本不存在")


def normalized(value):
    return unicodedata.normalize("NFKC", value).casefold().strip()


def current_entries(conn):
    registered = conn.execute(text("""
        SELECT DISTINCT ON (knowledge_id) knowledge_id,entry
        FROM vision_library_versions ORDER BY knowledge_id,registered_at DESC,version DESC
    """)).all()
    entries = {item["knowledge_id"]: item for item in packaged_entries()}
    entries.update(dict(registered))
    return entries


@router.get("/search")
def search(request: Request, q: str = Query(default="", max_length=100)):
    current(request)
    query = normalized(q)
    if not query:
        return {"status": "empty", "items": []}
    try:
        with request.app.state.engine.connect() as conn:
            entries = current_entries(conn)
        matches = []
        for knowledge_id, entry in entries.items():
            term = normalized(f"{entry['label']} {ALIASES.get(knowledge_id, '')}")
            haystack = normalized(" ".join((term, entry["concept"]["text"], entry["source"]["title"])))
            parts = query.split()
            if all(part in haystack for part in parts):
                matches.append((not all(part in term for part in parts), knowledge_id, public_entry(entry)))
        matches.sort(key=lambda row: (row[0], row[1]))
        return {"status": "matched" if matches else "no_match", "items": [row[2] for row in matches[:50]]}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "知识检索暂不可用") from exc


@router.get("/history")
def history(request: Request, before: int = Query(default=0, ge=0, le=10000)):
    owner = current(request)["id"]
    try:
        with request.app.state.engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT entry,read_at FROM vision_library_readings
                WHERE owner_id=:owner ORDER BY read_at DESC,knowledge_id,version
                OFFSET :offset LIMIT 51
            """), {"owner": owner, "offset": before}).mappings().all()
        return {"items": [{**public_entry(row["entry"]), "read_at": row["read_at"]} for row in rows[:50]],
                "next_offset": before + 50 if len(rows) > 50 else None}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "阅读历史暂不可用") from exc


@router.get("/research-targets")
def research_targets(request: Request, q: str = Query(default="", max_length=100)):
    owner = current(request)["id"]
    try:
        with request.app.state.engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT run.id AS run_id, COALESCE(rec.display_name,i.source_label) AS display_name
                FROM vision_image_records rec
                JOIN vision_image_inputs i ON i.id=rec.input_id AND i.owner_id=rec.owner_id
                JOIN LATERAL (
                    SELECT id,status FROM vision_research_runs
                    WHERE record_id=rec.id AND owner_id=rec.owner_id ORDER BY run_number DESC LIMIT 1
                ) run ON run.status='succeeded'
                WHERE rec.owner_id=:owner AND NOT rec.archived AND
                      (:q='' OR strpos(lower(COALESCE(rec.display_name,i.source_label)),lower(:q))>0)
                ORDER BY rec.updated_at DESC,rec.id DESC LIMIT 50
            """), {"owner":owner,"q":q.strip()}).mappings().all()
        return {"items": [{"run_id":str(row["run_id"]),"display_name":row["display_name"]} for row in rows]}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "可选研究暂不可用") from exc


@router.post("/entries/{knowledge_id}/{version}/open")
def open_entry(knowledge_id: str, version: str, request: Request):
    require_origin(request)
    owner = current(request)["id"]
    try:
        with request.app.state.engine.begin() as conn:
            value = resolve_entry(conn, owner, knowledge_id, version)
            entry = {key: data for key, data in value.items() if key != "version"}
            conn.execute(text("""
                INSERT INTO vision_library_readings(owner_id,knowledge_id,version,entry)
                VALUES(:owner,:id,:version,CAST(:entry AS jsonb))
                ON CONFLICT(owner_id,knowledge_id,version) DO UPDATE SET read_at=clock_timestamp()
            """), {"owner": owner, "id": knowledge_id, "version": version, "entry": canonical(entry)})
            return value
    except SQLAlchemyError as exc:
        raise HTTPException(503, "知识版本读取失败") from exc


def checked_entry(raw):
    def fields(value, names):
        if not isinstance(value, dict) or set(value) != set(names):
            raise ValueError("invalid entry shape")
        if any(not isinstance(v, str) or not v.strip() or len(v) > 8192 for v in value.values()):
            raise ValueError("invalid entry text")
        return value

    if not isinstance(raw, dict) or set(raw) != {
        "knowledge_id", "label", "corpus_version", "concept", "excerpt", "source", "license", "limitation"
    }:
        raise ValueError("invalid entry shape")
    fields({k: raw[k] for k in ("knowledge_id", "label", "corpus_version", "limitation")},
           ("knowledge_id", "label", "corpus_version", "limitation"))
    if not ENTRY_ID.fullmatch(raw["knowledge_id"]):
        raise ValueError("invalid knowledge id")
    fields(raw["concept"], ("text",))
    fields(raw["excerpt"], ("text",))
    fields(raw["source"], ("title", "organization", "version", "location", "url"))
    fields(raw["license"], ("name", "url"))
    for section in ("source", "license"):
        value = raw[section]["url"]
        parts = urlsplit(value)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.password is not None or "\\" in value or any(c.isspace() for c in value)):
            raise ValueError("invalid source link")
    return raw


def register(conn, raw):
    entry = checked_entry(raw)
    version = digest(entry)
    conn.execute(text("""
        INSERT INTO vision_library_versions(knowledge_id,version,entry)
        VALUES(:id,:version,CAST(:entry AS jsonb)) ON CONFLICT DO NOTHING
    """), {"id": entry["knowledge_id"], "version": version, "entry": canonical(entry)})
    return version


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "register":
        raise SystemExit("Use register <reviewed-entry.json>")
    from .config import Settings
    from .db import build_engine

    engine = build_engine(Settings.from_env())
    try:
        with engine.begin() as conn:
            version = register(conn, json.loads(Path(sys.argv[2]).read_text()))
        print(version)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
