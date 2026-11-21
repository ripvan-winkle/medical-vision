"""Owner-scoped record queries and snapshot-consistent pagination."""

import hashlib
import json
import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .cursors import decode_cursor, encode_cursor
from .identity import COOKIE, current

OPTIONS = {
    "analysis": {"unrun", "queued", "running", "succeeded", "failed", "interrupted"},
    "review": {"unsaved", "unreviewed", "partial", "complete"},
    "source": {"sample", "upload"},
    "sort": {"created_desc", "created_asc", "updated_desc", "updated_asc", "saved_desc", "saved_asc"},
}
PARAMETERS = {*OPTIONS, "mode", "cursor", "page", "page_size", "start", "end", "from", "until", "zone", "q"}

BASE = """
WITH records AS (
    SELECT r.id, r.created_at, r.archived, r.metadata_version,
        GREATEST(r.updated_at, run.updated_at, rev.saved_at) AS updated_at,
        COALESCE(r.display_name, i.source_label) AS display_name,
        i.source_label, i.source_kind, run.status AS run_status, run.id AS run_id,
        run.run_number,
        rev.id AS revision_id, rev.number AS revision_number, rev.saved_at AS revision_saved_at,
        saved.id AS saved_revision_id, saved.number AS saved_revision_number,
        saved.saved_at, saved.run_id AS saved_run_id, saved.run_number AS saved_run_number,
        CASE WHEN rev.id IS NULL THEN 'unsaved'
             WHEN opinions.filled = 0 THEN 'unreviewed'
             WHEN opinions.filled = 5 THEN 'complete'
             ELSE 'partial' END AS review_status
    FROM vision_image_records r
    JOIN vision_image_inputs i ON i.id=r.input_id AND i.owner_id=r.owner_id
    LEFT JOIN LATERAL (SELECT * FROM vision_research_runs WHERE record_id=r.id AND owner_id=r.owner_id ORDER BY run_number DESC LIMIT 1) run ON true
    LEFT JOIN LATERAL (
        SELECT id, number, saved_at, content FROM vision_revisions
        WHERE run_id=run.id AND owner_id=r.owner_id ORDER BY number DESC LIMIT 1
    ) rev ON true
    LEFT JOIN LATERAL (
        SELECT v.id, v.number, v.saved_at, rr.id AS run_id, rr.run_number
        FROM vision_research_runs rr
        JOIN vision_revisions v ON v.run_id=rr.id AND v.owner_id=rr.owner_id AND v.record_id=rr.record_id
        WHERE rr.record_id=r.id AND rr.owner_id=r.owner_id
        ORDER BY v.saved_at DESC, rr.run_number DESC, v.number DESC, v.id DESC
        LIMIT 1
    ) saved ON true
    LEFT JOIN LATERAL (
        SELECT count(*) AS filled FROM generate_series(1,5) AS e(n)
        WHERE rev.content -> 'items' -> ('E' || e.n) ->> 'opinion'
            IN ('认可', '存疑', '不同意')
    ) opinions ON rev.id IS NOT NULL
    WHERE r.owner_id=:owner AND r.archived=:archived
)
"""


def validate_fields(request: Request) -> None:
    values = request.query_params
    if set(values) - PARAMETERS or any(len(values.getlist(k)) != 1 for k in values):
        raise HTTPException(400, "查询参数无效或重复")


def dates(values):
    start, end = values.get("start"), values.get("end")
    lower, upper = values.get("from"), values.get("until")
    zone = values.get("zone")
    if not any(k in values for k in ("start", "end", "from", "until", "zone")):
        return {}
    try:
        if any(not values[k] for k in ("start", "end", "from", "until", "zone") if k in values):
            raise ValueError
        if not zone or not (start or end) or bool(start) != bool(lower) or bool(end) != bool(upper):
            raise ValueError
        local = ZoneInfo(zone)
        result = {}
        for label, day, instant, advance in (("lower", start, lower, 0), ("upper", end, upper, 1)):
            if day and instant:
                parsed = date.fromisoformat(day)
                if parsed.isoformat() != day:
                    raise ValueError
                supplied = datetime.fromisoformat(instant)
                expected = datetime.combine(parsed + timedelta(days=advance), time.min, local)
                if supplied.tzinfo is None or supplied != expected.astimezone(UTC):
                    raise ValueError
                result[label] = supplied.astimezone(UTC)
        if start and end and start > end:
            raise ValueError
        return result
    except (ValueError, ZoneInfoNotFoundError, OverflowError) as exc:
        raise HTTPException(400, "创建日期、时间范围或时区无效") from exc


def query_records(request: Request, cursor: str, mode: str, *, page: int | None = None, page_size: int = 20) -> dict:
    user = current(request)
    values = request.query_params
    options = {key: values[key] for key in OPTIONS if key in values}
    if any(value not in OPTIONS[key] for key, value in options.items()):
        raise HTTPException(400, "筛选或排序条件无效")
    sort = options.pop("sort", "created_desc")
    column, direction = sort.split("_")
    order = f"{column}_at {direction} NULLS LAST, id {direction}"
    keyword = values.get("q", "").strip()
    if len(keyword) > 80 or any(ord(char) < 32 or ord(char) == 127 for char in keyword):
        raise HTTPException(400, "搜索关键词无效")
    keyword = keyword.lower()
    bounds = dates(values)
    scope_values = [mode, sort, options, {key: value.isoformat() for key, value in bounds.items()}, keyword]
    if page is not None:
        scope_values.append(page_size)
    scope = hashlib.sha256(json.dumps(scope_values, sort_keys=True).encode()).hexdigest()
    session = request.cookies[COOKIE]
    kind = "record_snapshot" if page is not None else "record_query"
    bound = decode_cursor(cursor, kind, user["id"], session, scope) if cursor else None
    offset = (page - 1) * page_size if page is not None else bound["after"] if bound else 0
    params = {"owner": user["id"], "archived": mode == "archived", **options, **bounds,
              "offset": offset, "page_size": page_size}
    if keyword:
        params["keyword"] = keyword
        params["number_prefix"] = keyword.replace("-", "") if re.fullmatch(r"[0-9a-f-]+", keyword) else ""
    expressions = {
        "analysis": "COALESCE(run_status, 'unrun')=:analysis",
        "review": "review_status=:review",
        "source": "source_kind=:source",
        "lower": "created_at>=:lower",
        "upper": "created_at<:upper",
        "keyword": """(strpos(lower(display_name), lower(:keyword)) > 0 OR
            (length(:number_prefix) >= 8 AND
                starts_with(replace(id::text, '-', ''), :number_prefix)))""",
    }
    where = " AND ".join(expressions[key] for key in expressions if key in params) or "true"
    try:
        with request.app.state.engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
            count, digest = conn.execute(text(BASE + f"""
                SELECT count(*), md5(COALESCE(string_agg(id::text, ',' ORDER BY {order}), ''))
                FROM records WHERE {where}
            """), params).one()
            if bound and bound["high"] != digest:
                raise HTTPException(409, "记录已变化，请返回第一页")
            rows = conn.execute(text(BASE + f"""
                SELECT * FROM records WHERE {where} ORDER BY {order} LIMIT :page_size OFFSET :offset
            """), params).mappings().all()
            counts = conn.execute(text("""
                SELECT count(*) FILTER (WHERE NOT archived) AS active,
                       count(*) FILTER (WHERE archived) AS archived
                FROM vision_image_records WHERE owner_id=:owner
            """), params).mappings().one()
        cursor_data = {"kind": kind, "owner": str(user["id"]), "scope": scope, "high": digest}
        has_more = offset + page_size < count
        paging = {"snapshot_cursor": encode_cursor(cursor_data, session), "page_size": page_size} if page is not None else {
            "next_cursor": encode_cursor({**cursor_data, "after": offset + page_size}, session) if has_more else None,
        }
        items = []
        for row in rows:
            item = dict(row)
            revision = item.pop("revision_id")
            number = item.pop("revision_number")
            saved = item.pop("revision_saved_at")
            item["latest_revision"] = {"id": revision, "number": number, "saved_at": saved} if revision else None
            latest_saved = {
                "id": item.pop("saved_revision_id"),
                "number": item.pop("saved_revision_number"),
                "saved_at": item.pop("saved_at"),
                "run_id": item.pop("saved_run_id"),
                "run_number": item.pop("saved_run_number"),
            }
            item["latest_saved_revision"] = latest_saved if latest_saved["id"] else None
            item["status"] = item["run_status"] or "未运行"
            items.append(item)
        return {"items": items, **paging, "counts": dict(counts), "matched_count": count,
                "mode": mode, "page": offset // page_size + 1, "has_more": has_more}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc
