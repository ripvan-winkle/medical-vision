"""Authenticated, owner-bound staging and records. No model execution."""

import hashlib
import json
import os
import tempfile
import unicodedata
import uuid
from io import BytesIO
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .cv_contract import configuration_summary
from .identity import current, require_origin
from .images import (
    MAX_BYTES,
    ImageInputError,
    UnsupportedImageDepth,
    normalize_image,
    require_research_bit_depth,
)
from .record_listing import PARAMETERS, query_records, validate_fields
from .sample_learning import for_registered_sample, for_sample_input
from .sample_provenance import REGISTERED_SAMPLE_HASHES, processing_for_sample

router = APIRouter(prefix="/api")
QUOTA_BYTES = 1024 * 1024 * 1024
MAX_PENDING = 5
LOCAL_SAMPLE_MANIFEST = (
    Path(__file__).resolve().parents[4]
    / "data/samples/approved/manifest.json"
)


class Confirmation(BaseModel):
    confirmed: bool


class OrganizationWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=0, strict=True)
    display_name: str | None = None
    archived: StrictBool | None = None

    @field_validator("display_name")
    @classmethod
    def validate_name(cls, value):
        if value is None:
            return value
        if any(unicodedata.category(c) == "Cc" or c in "\u2028\u2029" for c in value):
            raise ValueError("名称不能包含换行或控制字符")
        name = value.strip()
        if not 1 <= len(name) <= 80:
            raise ValueError("名称须为 1–80 个字符")
        return name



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


def verified_private_image(path: Path, saved_sha256: str) -> bytes:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != saved_sha256:
        raise OSError("Saved image digest mismatch")
    return data


def cleanup_expired(engine, *, input_id: uuid.UUID | None = None) -> int:
    root = image_root()
    removed = 0
    with engine.begin() as conn:
        if not conn.execute(
            text("SELECT to_regclass('public.vision_image_inputs')")
        ).scalar_one():
            return 0
        selected = "AND i.id=:id" if input_id is not None else ""
        rows = (
            conn.execute(
                text(f"""SELECT i.id,i.storage_key FROM vision_image_inputs i
                    WHERE i.expires_at<=now() {selected}
                      AND NOT EXISTS (SELECT 1 FROM vision_image_records r WHERE r.input_id=i.id)
                    FOR UPDATE SKIP LOCKED
                """),
                {"id": input_id} if input_id is not None else {},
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
        learning = (
            for_registered_sample(item["id"], item.get("input_sha256"), item["sha256"])
            if available
            else None
        )
        result.append(
            {
                "id": item["id"],
                "label": item.get("label", item["id"]),
                "available": available,
                "view_evidence": str(item.get("view_evidence") or "未记录") if available else None,
                "sha256": item.get("sha256") if available else None,
                "input_sha256": item.get("input_sha256") if available else None,
                "processing": processing_for_sample(item) if available else None,
                **({"sample_learning": learning} if learning else {}),
            }
        )
    return result


@router.get("/samples/{sample_id}/image")
def sample_image(sample_id: str, request: Request) -> Response:
    current(request)
    item = next((x for x in sample_catalog() if x.get("id") == sample_id), None)
    data = approved_sample_bytes(item)
    return Response(
        data,
        media_type="image/png",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def approved_sample_bytes(item: dict | None) -> bytes:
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
    return data


@router.get("/samples/{sample_id}/guide")
def sample_guide(sample_id: str, request: Request) -> dict:
    user = current(request)
    hashes = REGISTERED_SAMPLE_HASHES.get(sample_id)
    if not hashes:
        raise HTTPException(404, "样例指南不可用")
    catalog = next(item for item in sample_catalog() if item["id"] == sample_id)
    available = False
    if (catalog.get("input_sha256"), catalog.get("sha256")) == hashes:
        try:
            approved_sample_bytes(catalog)
            available = True
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
    try:
        with request.app.state.engine.connect() as conn:
            row = conn.execute(text("""
                SELECT r.id, run.id AS run_id, run.status, rev.id AS revision_id
                FROM vision_image_records r
                JOIN vision_image_inputs i ON i.id=r.input_id AND i.owner_id=r.owner_id
                LEFT JOIN LATERAL (
                    SELECT id, status, updated_at FROM vision_research_runs
                    WHERE record_id=r.id AND owner_id=r.owner_id ORDER BY run_number DESC LIMIT 1
                ) run ON true
                LEFT JOIN LATERAL (
                    SELECT id, saved_at FROM vision_revisions
                    WHERE run_id=run.id AND owner_id=r.owner_id ORDER BY number DESC LIMIT 1
                ) rev ON true
                WHERE r.owner_id=:owner AND NOT r.archived
                  AND i.source_kind='sample' AND i.input_sha256=:hash
                ORDER BY GREATEST(r.updated_at,run.updated_at,rev.saved_at) DESC, r.id
                LIMIT 1
            """), {"owner": user["id"], "hash": hashes[1]}).mappings().first()
    except SQLAlchemyError as exc:
        raise HTTPException(503, "样例研究记录暂不可用") from exc
    return {"label": catalog.get("label", sample_id), "available": available, "record": dict(row) if row else None}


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
        require_research_bit_depth(data)
        normalized = normalize_image(data)
    except UnsupportedImageDepth as exc:
        raise HTTPException(415, str(exc)) from exc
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
    learning = for_sample_input(row["source_kind"], row["input_sha256"])
    if learning:
        result["sample_learning"] = learning
    service = getattr(request.app.state, "explanation_service", None)
    result["research_settings"] = {
        **configuration_summary(),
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


@router.delete("/image-inputs/{input_id}")
def discard_input(input_id: uuid.UUID, request: Request) -> dict:
    require_origin(request)
    user = current(request)
    engine = request.app.state.engine
    try:
        with engine.begin() as conn:
            owned = conn.execute(text("""
                SELECT id FROM vision_image_inputs WHERE id=:id AND owner_id=:owner FOR UPDATE
            """), {"id": input_id, "owner": user["id"]}).scalar_one_or_none()
            if owned is None:
                raise HTTPException(404, "输入不存在")
            if conn.execute(text("""
                SELECT EXISTS(SELECT 1 FROM vision_image_records WHERE input_id=:id)
            """), {"id": input_id}).scalar_one():
                raise HTTPException(409, "影像记录已创建")
            conn.execute(text("""
                UPDATE vision_image_inputs SET expires_at=LEAST(expires_at,now()) WHERE id=:id
            """), {"id": input_id})
    except SQLAlchemyError as exc:
        raise HTTPException(503, "暂存图片处理失败") from exc
    try:
        cleanup_expired(engine, input_id=input_id)
    except (SQLAlchemyError, HTTPException):
        # The expired source is inaccessible and can be reclaimed later.
        pass
    return {"status": "discarded"}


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
                require_research_bit_depth(verified_private_image(private_file(row[0]), row[1]))
            except UnsupportedImageDepth as exc:
                raise HTTPException(415, str(exc)) from exc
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
def records(request: Request, page: int | None = None, cursor: str | None = None, mode: str = "active",
            page_size: int | None = None) -> dict:
    validate_fields(request)
    if mode not in {"active", "archived"}:
        raise HTTPException(400, "列表模式无效")
    if page_size is not None:
        if not 1 <= page_size <= 100 or (page is not None and not 1 <= page <= 2_147_483_647):
            raise HTTPException(400, "页码或每页条数无效")
        return query_records(request, cursor or "", mode, page=page if page is not None else 1, page_size=page_size)
    if page is not None and set(request.query_params) & (PARAMETERS - {"page", "mode"}):
        raise HTTPException(400, "分页参数冲突")
    if page is None:
        return query_records(request, cursor or "", mode)
    if page < 1:
        raise HTTPException(400, "页码无效")
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            rows = (
                conn.execute(
                    text(
                        "SELECT r.id,r.updated_at,r.display_name,r.archived,r.metadata_version,i.source_label,i.source_kind,run.status AS run_status FROM vision_image_records r JOIN vision_image_inputs i ON i.id=r.input_id LEFT JOIN LATERAL (SELECT * FROM vision_research_runs WHERE record_id=r.id AND owner_id=r.owner_id ORDER BY run_number DESC LIMIT 1) run ON true WHERE r.owner_id=:owner AND r.archived=:archived ORDER BY r.updated_at DESC,r.id DESC LIMIT 21 OFFSET :offset"
                    ),
                    {"owner": user["id"], "archived": mode == "archived", "offset": (page - 1) * 20},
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
                        "status": row["run_status"] or "未运行",
                        "run_status": row["run_status"],
                        "display_name": row["display_name"] or row["source_label"],
                        "archived": row["archived"],
                        "metadata_version": row["metadata_version"],
                    }
                    for row in rows[:20]
                ],
                "page": page,
                "has_more": len(rows) > 20,
            }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc


@router.get("/image-records-recent")
def recent_records(request: Request) -> dict:
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            rows = conn.execute(text("SELECT r.id, r.display_name, i.source_label, run.id AS run_id, run.status, GREATEST(r.updated_at,run.updated_at,rev.saved_at) AS updated_at FROM vision_image_records r JOIN vision_image_inputs i ON i.id=r.input_id AND i.owner_id=r.owner_id JOIN LATERAL (SELECT * FROM vision_research_runs WHERE record_id=r.id AND owner_id=r.owner_id ORDER BY run_number DESC LIMIT 1) run ON true LEFT JOIN LATERAL (SELECT saved_at FROM vision_revisions v WHERE v.run_id=run.id AND v.owner_id=r.owner_id ORDER BY v.number DESC LIMIT 1) rev ON true WHERE r.owner_id=:owner AND NOT r.archived ORDER BY GREATEST(r.updated_at,run.updated_at,rev.saved_at) DESC,r.id DESC LIMIT 5"), {"owner":user["id"]}).mappings().all()
            return {"items":[{"id":str(x["id"]),"display_name":x["display_name"] or x["source_label"],"source_label":x["source_label"],"run_id":str(x["run_id"]),"status":x["status"],"updated_at":x["updated_at"]} for x in rows]}
    except SQLAlchemyError as exc:
        raise HTTPException(503,"最近研究暂不可用") from exc


@router.put("/image-records/{record_id}/organization", response_model=None)
def update_organization(record_id: uuid.UUID, request: Request, body: OrganizationWrite) -> dict | Response:
    require_origin(request)
    user = current(request)
    if body.display_name is None and body.archived is None:
        raise HTTPException(422, "请选择要修改的整理信息")
    try:
        with request.app.state.engine.begin() as conn:
            row = conn.execute(text("SELECT r.display_name,r.archived,r.metadata_version,r.updated_at,i.source_label FROM vision_image_records r JOIN vision_image_inputs i ON i.id=r.input_id AND i.owner_id=r.owner_id WHERE r.id=:id AND r.owner_id=:owner FOR UPDATE OF r"), {"id":record_id,"owner":user["id"]}).mappings().first()
            if not row:
                raise HTTPException(404,"记录不存在")
            effective = row["display_name"] or row["source_label"]
            current_meta = {"id":str(record_id), "display_name":effective, "source_label":row["source_label"], "archived":row["archived"], "metadata_version":row["metadata_version"], "updated_at":row["updated_at"].isoformat()}
            if row["metadata_version"] != body.expected_version:
                return Response(content=json.dumps({"detail":"整理信息已变化", "current":current_meta},ensure_ascii=False), status_code=409, media_type="application/json")
            name = body.display_name if body.display_name is not None else effective
            archived = body.archived if body.archived is not None else row["archived"]
            if name == effective and archived == row["archived"]:
                return {"outcome":"unchanged", **current_meta}
            updated = conn.execute(text("UPDATE vision_image_records SET display_name=:name, archived=:archived, metadata_version=metadata_version+1, updated_at=clock_timestamp() WHERE id=:id AND owner_id=:owner RETURNING metadata_version,updated_at"), {"name": name if name != row["source_label"] or row["display_name"] is not None else None,"archived":archived,"id":record_id,"owner":user["id"]}).mappings().one()
            return {"outcome":"applied", "id":str(record_id),"display_name":name,"source_label":row["source_label"],"archived":archived,"metadata_version":updated["metadata_version"],"updated_at":updated["updated_at"].isoformat()}
    except SQLAlchemyError as exc:
        raise HTTPException(503,"整理信息暂不可用") from exc


@router.get("/image-records/{record_id}")
def record_detail(record_id: uuid.UUID, request: Request) -> dict:
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            row = (
                conn.execute(
                    text(
                        "SELECT r.created_at,GREATEST(r.updated_at,run.updated_at,rev.saved_at) AS updated_at,r.display_name,r.archived,r.metadata_version,run.id AS run_id,run.run_number,run.status AS run_status,rev.id AS revision_id,rev.number AS revision_number,rev.saved_at AS revision_saved_at,i.id AS input_id,i.source_kind,i.source_label,i.view_evidence,i.width,i.height,i.input_sha256,i.saved_sha256 FROM vision_image_records r JOIN vision_image_inputs i ON i.id=r.input_id LEFT JOIN LATERAL (SELECT * FROM vision_research_runs WHERE record_id=r.id AND owner_id=r.owner_id ORDER BY run_number DESC LIMIT 1) run ON true LEFT JOIN LATERAL (SELECT id,number,saved_at FROM vision_revisions WHERE run_id=run.id AND owner_id=r.owner_id ORDER BY number DESC LIMIT 1) rev ON true WHERE r.id=:id AND r.owner_id=:owner"
                    ),
                    {"id": record_id, "owner": user["id"]},
                )
                .mappings()
                .first()
            )
            if not row:
                raise HTTPException(404, "记录不存在")
            result = dict(row)
            result["id"] = str(record_id)
            result["input_id"] = str(result["input_id"])
            result["display_name"] = row["display_name"] or row["source_label"]
            result["run_id"] = str(row["run_id"]) if row["run_id"] else None
            result["status"] = row["run_status"] or "未运行"
            result["latest_revision"] = (
                {"id": result.pop("revision_id"), "number": result.pop("revision_number"), "saved_at": result.pop("revision_saved_at")}
                if row["revision_id"] else None
            )
            for key in ("revision_id","revision_number","revision_saved_at"):
                result.pop(key,None)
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
