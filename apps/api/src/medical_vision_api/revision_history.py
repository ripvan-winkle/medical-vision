"""Owner-bound read-only revision history and immutable snapshot detail."""

import uuid

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .cursors import decode_cursor, encode_cursor
from .daily_knowledge_access import summary_readable
from .identity import COOKIE, current
from .result_overview import saved_reading_matches
from .review_drafts import digest, is_current_run, owned_record
from .revision_checks import view_check

router = APIRouter(prefix="/api")


@router.get("/research-runs/{run_id}/revisions")
def history(run_id: uuid.UUID, request: Request, cursor: str | None = None):
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            record_id = owned_record(conn, run_id, user["id"])
            run_number = conn.execute(
                text("SELECT run_number FROM vision_research_runs WHERE id=:id"),
                {"id":run_id},
            ).scalar_one()
            bound = (
                decode_cursor(
                    cursor, "history", user["id"], request.cookies[COOKIE], str(run_id)
                )
                if cursor
                else None
            )
            high = (
                bound["high"]
                if bound
                else conn.execute(
                    text(
                        "SELECT COALESCE(max(number),0) FROM vision_revisions WHERE run_id=:run AND owner_id=:owner"
                    ),
                    {"run": run_id, "owner": user["id"]},
                ).scalar_one()
            )
            after = bound["after"] if bound else high + 1
            rows = (
                conn.execute(
                    text(
                        "SELECT id,number,saved_at FROM vision_revisions WHERE run_id=:run AND owner_id=:owner AND number<=:high AND number<:after ORDER BY number DESC LIMIT 21"
                    ),
                    {"run": run_id, "owner": user["id"], "high": high, "after": after},
                )
                .mappings()
                .all()
            )
            visible = rows[:20]
            next_cursor = (
                encode_cursor(
                    {
                        "kind": "history",
                        "owner": str(user["id"]),
                        "scope": str(run_id),
                        "high": high,
                        "after": visible[-1]["number"],
                    },
                    request.cookies[COOKIE],
                )
                if len(rows) > 20
                else None
            )
            return {
                "record_id": record_id,
                "run_number": run_number,
                "items": [
                    {
                        "id": str(row["id"]),
                        "number": row["number"],
                        "saved_at": row["saved_at"],
                    }
                    for row in visible
                ],
                "next_cursor": next_cursor,
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "历史服务暂不可用") from exc


@router.get("/research-runs/{run_id}/revisions/{revision_id}")
def detail(run_id: uuid.UUID, revision_id: uuid.UUID, request: Request):
    user = current(request)
    try:
        with request.app.state.engine.connect().execution_options(
            isolation_level="REPEATABLE READ"
        ) as conn:
            record=owned_record(conn, run_id, user["id"])
            row = (
                conn.execute(
                    text(
                        "SELECT r.id,r.number,r.saved_at,r.content,r.content_digest,r.source_snapshot,r.source_digest,r.parent_id,to_jsonb(r)->>'continuation_source_id' AS continuation_source_id,(r.number=(SELECT max(x.number) FROM vision_revisions x WHERE x.run_id=r.run_id)) AS is_latest FROM vision_revisions r WHERE r.id=:revision AND r.run_id=:run AND r.owner_id=:owner"
                    ),
                    {"revision": revision_id, "run": run_id, "owner": user["id"]},
                )
                .mappings()
                .first()
            )
            if not row:
                raise HTTPException(404, "版本不存在或无权访问")
            if not saved_reading_matches(row["source_snapshot"]):
                raise HTTPException(409, "版本解读快照无法核对")
            if "review_bindings" in row["content"] and digest(row["content"]) != row["content_digest"]:
                raise HTTPException(409, "版本复核正文无法核对")
            lineage={}
            if row["continuation_source_id"]:
                numbers=dict(conn.execute(text("""
                    SELECT id::text, number FROM vision_revisions WHERE run_id=:run AND owner_id=:owner
                """),{"run":run_id,"owner":user["id"]}).all())
                source=row["continuation_source_id"]
                parent=str(row["parent_id"])
                lineage={"continuation_source":{"id":source,"number":numbers[source]},
                         "parent":{"id":parent,"number":numbers[parent]}}
            comparison = None
            basis_id = row["continuation_source_id"] or row["parent_id"]
            if basis_id:
                basis = conn.execute(
                    text("""
                        SELECT id,number,content->'items' AS items,content->'review_bindings' AS review_bindings
                        FROM vision_revisions
                        WHERE id=:id AND run_id=:run AND owner_id=:owner AND source_digest=:source
                    """),
                    {"id": basis_id, "run": run_id, "owner": user["id"], "source": row["source_digest"]},
                ).mappings().first()
                if basis and isinstance(basis["items"], dict):
                    passages = (basis["review_bindings"] or {}) if "review_bindings" in row["content"] else {}
                    comparison = {
                        "id": str(basis["id"]),
                        "number": basis["number"],
                        "texts": {
                            ref: passages.get(ref, item)["text"]
                            for ref, item in basis["items"].items()
                            if isinstance(item, dict) and isinstance(item.get("text"), str)
                        },
                    }
            if not summary_readable(conn, request.app.state.generation_services, user["id"], row["content"].get("summary", [])):
                raise HTTPException(403, "版本包含已撤权的知识内容")
            return {
                "can_continue": not row["is_latest"] and is_current_run(conn,run_id,record,user["id"]),
                "revision": {
                    "id": str(row["id"]),
                    "number": row["number"],
                    "saved_at": row["saved_at"],
                    "is_latest": row["is_latest"],
                    **lineage,
                },
                "content": row["content"],
                "source": row["source_snapshot"],
                "source_digest": row["source_digest"],
                "comparison": comparison,
                "comparison_uses_revision": bool(basis_id),
                "check": view_check(conn, run_id, revision_id),
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "历史服务暂不可用") from exc
