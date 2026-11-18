"""Owner-bound, fixed knowledge entries; no network or model calls."""

import json
import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError

from .identity import current
from .research import get_owned
from .review_drafts import digest

router = APIRouter(prefix="/api")
CATALOG = Path(__file__).with_name("knowledge_catalog.json")
FIELDS = (
    "label",
    "concept",
    "limitation",
    "excerpt",
    "title",
    "organization",
    "version",
    "location",
    "url",
)


class KnowledgeError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def load_entry(reference: str) -> dict[str, str]:
    configured = os.environ.get("VISION_KNOWLEDGE_CATALOG")
    if configured == "":
        raise KnowledgeError("not_configured")
    path = Path(configured) if configured is not None else CATALOG
    try:
        if not path.is_absolute():
            raise KnowledgeError("not_configured")
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise TypeError("invalid catalog")
        entry = value.get(reference)
        if entry is None:
            raise KnowledgeError("not_found")
        if not isinstance(entry, dict) or any(
            not isinstance(entry.get(k), str) or not entry[k].strip() for k in FIELDS
        ):
            raise ValueError("invalid entry")
        parts = urlsplit(entry["url"])
        if (
            parts.scheme != "https"
            or parts.hostname
            not in ("www.cancer.gov", "www.nhlbi.nih.gov", "pmc.ncbi.nlm.nih.gov")
            or parts.username
            or parts.password
        ):
            raise ValueError("invalid link")
        return {key: entry[key] for key in FIELDS}
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise KnowledgeError("read_failed") from exc


@router.get("/research-runs/{run_id}/knowledge/{reference}")
def knowledge(run_id: uuid.UUID, reference: str, request: Request) -> dict:
    user = current(request)
    try:
        with request.app.state.engine.connect() as conn:
            get_owned(conn, run_id, user["id"])
    except SQLAlchemyError as exc:
        raise HTTPException(503, "知识服务暂不可用") from exc
    if reference not in {f"E{i}" for i in range(1, 6)}:
        raise HTTPException(404, "条目不存在")
    try:
        visible = {"reference": reference, **load_entry(reference)}
        return {**visible, "display_sha256": digest(visible)}
    except KnowledgeError as exc:
        status = 404 if exc.code == "not_found" else 503
        raise HTTPException(status, {"code": exc.code}) from None
