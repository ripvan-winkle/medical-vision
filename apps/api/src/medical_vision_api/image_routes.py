"""Authenticated, owner-bound staging and records. No model execution."""

import hashlib
import json
import os
import tempfile
import uuid
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .cursors import decode_cursor, encode_cursor
from .identity import COOKIE, current, require_origin
from .images import MAX_BYTES, ImageInputError, normalize_image
from .sample_provenance import processing_for_sample

router = APIRouter(prefix="/api")
QUOTA_BYTES = 1024 * 1024 * 1024
MAX_PENDING = 5
LOCAL_SAMPLE_MANIFEST = (
    Path(__file__).resolve().parents[4]
    / "data/samples/approved/manifest.json"
)


class Confirmation(BaseModel):
    confirmed: bool


def image_root() -> Path:
    value = os.environ.get("VISION_IMAGE_ROOT", "")
    if not value:
        raise HTTPException(503, "影像存储未配置")
    root = Path(value)
    if not root.is_absolute() or not root.is_dir():
        raise HTTPException(503, "影像存储不可用")
    return root


def sample_catalog() -> list[dict]:
    manifest = os.environ.get("VISION_SAMPLE_MANIFEST")
    if (
        manifest is None
        and os.environ.get("VISION_LOCAL_HTTP") == "1"
        and LOCAL_SAMPLE_MANIFEST.is_file()
    ):
        manifest = str(LOCAL_SAMPLE_MANIFEST)
    if not manifest:
        return [
            {"id": f"sample-{n}", "label": f"样例 {n}", "available": False}
            for n in range(1, 6)
        ]
    try:
        manifest_path = Path(manifest)
        data = json.loads(manifest_path.read_text())
        if not isinstance(data, list) or len(data) != 5:
            raise ValueError("bad catalog")
        if {item["id"] for item in data} != {f"sample-{n}" for n in range(1, 6)}:
            raise ValueError("bad ids")
        for item in data:
            if isinstance(item.get("path"), str):
                path = Path(item["path"])
                if (
                    not path.is_absolute()
                    and path.name == item["path"]
                    and path.name not in ("", "..")
                ):
                    item["path"] = str(manifest_path.parent.resolve() / path)
        return data
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "样例清单不可用") from exc


def private_file(key: str) -> Path:
    if not key or not all(c in "0123456789abcdef" for c in key) or len(key) != 32:
        raise HTTPException(404, "记录不存在")
    return image_root() / (key + ".png")


def cleanup_expired(engine) -> int:
    root = image_root()
    removed = 0
    with engine.begin() as conn:
        if not conn.execute(
            text("SELECT to_regclass('public.vision_image_inputs')")
        ).scalar_one():
            return 0
        rows = (
            conn.execute(
                text(
                    "SELECT i.id,i.storage_key FROM vision_image_inputs i WHERE i.expires_at<=now() AND NOT EXISTS (SELECT 1 FROM vision_image_records r WHERE r.input_id=i.id) FOR UPDATE SKIP LOCKED"
                )
            )
            .mappings()
            .all()
        )
        for row in rows:
            try:
                (root / (row["storage_key"] + ".png")).unlink(missing_ok=True)
            except OSError:
                continue
            conn.execute(
                text("DELETE FROM vision_image_inputs WHERE id=:id"), {"id": row["id"]}
            )
            removed += 1
    return removed


@router.get("/samples")
def samples(request: Request) -> list[dict]:
    current(request)
    result = []
    for item in sample_catalog():
        available = False
        if item.get("approved") is True:
            try:
                path = Path(item["path"])
                available = (
                    path.is_absolute()
                    and path.is_file()
                    and path.resolve() == path
                    and hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
                )
            except (OSError, KeyError, TypeError):
                pass
        result.append(
            {
                "id": item["id"],
                "label": item.get("label", item["id"]),
                "available": available,
                "view_evidence": str(item.get("view_evidence") or "未记录") if available else None,
                "sha256": item.get("sha256") if available else None,
                "input_sha256": item.get("input_sha256") if available else None,
                "processing": processing_for_sample(item) if available else None,
            }
        )
    return result


@router.get("/samples/{sample_id}/image")
def sample_image(sample_id: str, request: Request) -> Response:
    current(request)
    item = next((x for x in sample_catalog() if x.get("id") == sample_id), None)
    if not item or item.get("approved") is not True:
        raise HTTPException(404, "样例不可用")
    try:
        path = Path(item["path"])
        if not path.is_absolute() or path.resolve() != path or not path.is_file():
            raise ValueError("invalid path")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("hash mismatch")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(404, "样例不可用") from exc
    return Response(
        data,
        media_type="image/png",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/image-inputs")
async def stage(
    request: Request,
    sample_id: Annotated[str | None, Form()] = None,
    file: Annotated[UploadFile | None, File()] = None,
) -> dict:
    require_origin(request)
    user = current(request)
    form = await request.form()
    if len(form.getlist("file")) > 1 or len(form.getlist("sample_id")) > 1:
        raise HTTPException(400, "仅能选择一张图片或一个样例")
    if bool(form.getlist("sample_id")) == bool(form.getlist("file")):
        raise HTTPException(400, "请选择一个样例或上传一张图片")
    label = "上传图片"
    view = "未知"
    source = "upload"
    if sample_id:
        item = next((x for x in sample_catalog() if x.get("id") == sample_id), None)
        if not item or item.get("approved") is not True:
            raise HTTPException(404, "样例不可用")
        try:
            path = Path(item["path"])
            if not path.is_absolute() or path.resolve() != path or not path.is_file():
                raise ValueError("invalid path")
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise ValueError("hash mismatch")
            label = str(item["label"])
            view = str(item.get("view_evidence", "未知"))
            source = "sample"
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise HTTPException(404, "样例不可用") from exc
    else:
        assert file is not None
        data = await file.read(MAX_BYTES + 1)
    try:
        normalized = normalize_image(data)
    except ImageInputError as exc:
        raise HTTPException(400, str(exc)) from exc
    root = image_root()
    key = uuid.uuid4().hex
    final = private_file(key)
    staged = None
    try:
        uid = uuid.uuid4()
        with request.app.state.engine.begin() as conn:
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {"key": str(user["id"])},
            )
            pending = conn.execute(
                text(
                    "SELECT count(*) FROM vision_image_inputs i WHERE i.owner_id=:owner AND i.expires_at>now() AND NOT EXISTS (SELECT 1 FROM vision_image_records r WHERE r.input_id=i.id)"
                ),
                {"owner": user["id"]},
            ).scalar_one()
            used = conn.execute(
                text(
                    "SELECT coalesce(sum(bytes),0) FROM vision_image_inputs WHERE owner_id=:owner"
                ),
                {"owner": user["id"]},
            ).scalar_one()
            if pending >= MAX_PENDING:
                raise HTTPException(409, "未确认输入已达 5 个上限")
            if used + len(normalized.content) > QUOTA_BYTES:
                raise HTTPException(409, "私有影像配额不足")
            with tempfile.NamedTemporaryFile(
                dir=root, prefix=".stage-", delete=False
            ) as tmp:
                staged = Path(tmp.name)
                tmp.write(normalized.content)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(staged, final)
            staged = None
            conn.execute(
                text(
                    "INSERT INTO vision_image_inputs (id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES (:id,:owner,:source,:label,:view,:ih,:sh,:width,:height,:bytes,:key)"
                ),
                {
                    "id": uid,
                    "owner": user["id"],
                    "source": source,
                    "label": label,
                    "view": view,
                    "ih": hashlib.sha256(data).hexdigest(),
                    "sh": hashlib.sha256(normalized.content).hexdigest(),
                    "width": normalized.width,
                    "height": normalized.height,
                    "bytes": len(normalized.content),
                    "key": key,
                },
            )
        return {"id": str(uid)}
    except (OSError, SQLAlchemyError, HTTPException) as exc:
        if staged:
            staged.unlink(missing_ok=True)
        final.unlink(missing_ok=True)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(503, "影像保存失败") from exc


def owned_input(request: Request, uid: uuid.UUID) -> dict:
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            row = (
                conn.execute(
                    text(
                        "SELECT i.* FROM vision_image_inputs i WHERE i.id=:id AND i.owner_id=:owner AND (i.expires_at>now() OR EXISTS(SELECT 1 FROM vision_image_records r WHERE r.input_id=i.id))"
                    ),
                    {"id": uid, "owner": user["id"]},
                )
                .mappings()
                .first()
            )
            if not row:
                raise HTTPException(404, "记录不存在")
            return dict(row)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc


@router.get("/image-inputs/{input_id}")
def input_details(input_id: uuid.UUID, request: Request) -> dict:
    row = owned_input(request, input_id)
    result = {
        key: row[key]
        for key in (
            "source_kind",
            "source_label",
            "view_evidence",
            "width",
            "height",
            "input_sha256",
            "saved_sha256",
        )
    }
    cv_paths = [os.environ.get(key, "") for key in ("VISION_V03_CV_PYTHON", "VISION_V03_CV_MANIFEST", "VISION_V03_CV_WEIGHTS")]
    cv_configured = all(value and Path(value).is_absolute() and Path(value).is_file() for value in cv_paths)
    service = getattr(request.app.state, "explanation_service", None)
    result["research_settings"] = {
        "cv_configured": bool(cv_configured),
        "explanation_source": getattr(service, "source", None),
        "explanation_provider": "aliyun-bailian-beijing" if getattr(service, "source", None) == "external" else None,
        "explanation_model": getattr(getattr(service, "config", None), "model", None) if service else None,
    }
    return result


@router.get("/image-inputs/{input_id}/image")
def input_image(input_id: uuid.UUID, request: Request) -> FileResponse:
    row = owned_input(request, input_id)
    path = private_file(row["storage_key"])
    try:
        if (
            not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != row["saved_sha256"]
        ):
            raise HTTPException(404, "图片不可用")
    except OSError as exc:
        raise HTTPException(404, "图片不可用") from exc
    return FileResponse(
        path,
        media_type="image/png",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/image-inputs/{input_id}/confirm")
def confirm(input_id: uuid.UUID, request: Request, body: Confirmation) -> dict:
    require_origin(request)
    if not body.confirmed:
        raise HTTPException(400, "请先确认输入范围")
    user = current(request)
    try:
        with request.app.state.engine.begin() as conn:
            row = conn.execute(
                text(
                    "SELECT storage_key,saved_sha256 FROM vision_image_inputs WHERE id=:id AND owner_id=:owner FOR UPDATE"
                ),
                {"id": input_id, "owner": user["id"]},
            ).first()
            if not row:
                raise HTTPException(404, "记录不存在")
            existing = conn.execute(
                text("SELECT id FROM vision_image_records WHERE input_id=:id"),
                {"id": input_id},
            ).scalar_one_or_none()
            if existing:
                return {"id": str(existing)}
            valid = conn.execute(
                text("SELECT expires_at>now() FROM vision_image_inputs WHERE id=:id"),
                {"id": input_id},
            ).scalar_one()
            if not valid:
                raise HTTPException(404, "输入已过期")
            try:
                path = private_file(row[0])
                if (
                    not path.is_file()
                    or hashlib.sha256(path.read_bytes()).hexdigest() != row[1]
                ):
                    raise HTTPException(503, "图片不可用")
            except OSError as exc:
                raise HTTPException(503, "图片不可用") from exc
            rid = uuid.uuid4()
            conn.execute(
                text(
                    "INSERT INTO vision_image_records(id,owner_id,input_id) VALUES (:id,:owner,:input)"
                ),
                {"id": rid, "owner": user["id"], "input": input_id},
            )
        return {"id": str(rid)}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc


@router.get("/image-records")
def records(request: Request, page: int | None = None, cursor: str | None = None) -> dict:
    if page is not None and cursor is not None:
        raise HTTPException(400, "分页参数冲突")
    if cursor is not None:
        return cursor_records(request, cursor)
    page = page if page is not None else 1
    if page < 1:
        raise HTTPException(400, "页码无效")
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            rows = (
                conn.execute(
                    text(
                        "SELECT r.id,r.updated_at,i.source_label,i.source_kind FROM vision_image_records r JOIN vision_image_inputs i ON i.id=r.input_id WHERE r.owner_id=:owner ORDER BY r.updated_at DESC,r.id DESC LIMIT 21 OFFSET :offset"
                    ),
                    {"owner": user["id"], "offset": (page - 1) * 20},
                )
                .mappings()
                .all()
            )
            return {
                "items": [
                    {
                        "id": str(row["id"]),
                        "updated_at": row["updated_at"],
                        "source_label": row["source_label"],
                        "source_kind": row["source_kind"],
                        "status": "待分析",
                    }
                    for row in rows[:20]
                ],
                "page": page,
                "has_more": len(rows) > 20,
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc


def cursor_records(request: Request, cursor: str) -> dict:
    user = current(request)
    bound = decode_cursor(cursor,"records",user["id"],request.cookies[COOKIE]) if cursor else None
    try:
        with request.app.state.engine.connect() as conn:
            params = {"owner":user["id"]}
            where = ""
            if bound:
                where = "AND (r.created_at,r.id)<=(:high_time,:high_id) AND (r.created_at,r.id)<(:after_time,:after_id)"
                params.update(high_time=datetime.fromisoformat(bound["high"][0]),high_id=uuid.UUID(bound["high"][1]),after_time=datetime.fromisoformat(bound["after"][0]),after_id=uuid.UUID(bound["after"][1]))
            rows = conn.execute(text(f"SELECT r.id,r.created_at,GREATEST(r.updated_at,run.updated_at,rev.saved_at) AS updated_at,i.source_label,i.source_kind,run.status AS run_status,rev.id AS revision_id,rev.number AS revision_number,rev.saved_at AS revision_saved_at FROM vision_image_records r JOIN vision_image_inputs i ON i.id=r.input_id AND i.owner_id=r.owner_id LEFT JOIN vision_research_runs run ON run.record_id=r.id AND run.owner_id=r.owner_id LEFT JOIN LATERAL (SELECT v.id,v.number,v.saved_at FROM vision_revisions v WHERE v.run_id=run.id AND v.owner_id=r.owner_id ORDER BY v.number DESC LIMIT 1) rev ON true WHERE r.owner_id=:owner {where} ORDER BY r.created_at DESC,r.id DESC LIMIT 21"),params).mappings().all()
            visible = rows[:20]
            def key(row): return [row["created_at"].isoformat(),str(row["id"])]
            high = bound["high"] if bound else (key(visible[0]) if visible else None)
            next_cursor = encode_cursor({"kind":"records","owner":str(user["id"]),"scope":None,"high":high,"after":key(visible[-1])},request.cookies[COOKIE]) if len(rows)>20 else None
            return {"items":[{"id":str(row["id"]),"source_label":row["source_label"],"source_kind":row["source_kind"],"run_status":row["run_status"],"updated_at":row["updated_at"],"latest_revision":{"id":str(row["revision_id"]),"number":row["revision_number"],"saved_at":row["revision_saved_at"]} if row["revision_id"] else None} for row in visible],"next_cursor":next_cursor}
    except SQLAlchemyError as exc:
        raise HTTPException(503,"服务暂不可用") from exc


@router.get("/image-records/{record_id}")
def record_detail(record_id: uuid.UUID, request: Request) -> dict:
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            row = (
                conn.execute(
                    text(
                        "SELECT r.created_at,r.updated_at,i.id AS input_id,i.source_kind,i.source_label,i.view_evidence,i.width,i.height,i.input_sha256,i.saved_sha256 FROM vision_image_records r JOIN vision_image_inputs i ON i.id=r.input_id WHERE r.id=:id AND r.owner_id=:owner"
                    ),
                    {"id": record_id, "owner": user["id"]},
                )
                .mappings()
                .first()
            )
            if not row:
                raise HTTPException(404, "记录不存在")
            result = dict(row)
            result["input_id"] = str(result["input_id"])
            result["status"] = "待分析"
            return result
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc


@router.get("/image-records/{record_id}/image")
def record_image(record_id: uuid.UUID, request: Request) -> FileResponse:
    detail = record_detail(record_id, request)
    return input_image(uuid.UUID(detail["input_id"]), request)


@router.get("/image-records/{record_id}/thumbnail")
def record_thumbnail(record_id: uuid.UUID, request: Request) -> Response:
    detail = record_detail(record_id, request)
    row = owned_input(request, uuid.UUID(detail["input_id"]))
    try:
        data = private_file(row["storage_key"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != row["saved_sha256"]:
            raise HTTPException(404, "图片不可用")
        with Image.open(BytesIO(data)) as image:
            image.thumbnail((160, 160))
            output = BytesIO()
            image.save(output, format="PNG")
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        raise HTTPException(404, "图片不可用") from exc
    return Response(output.getvalue(), media_type="image/png", headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
