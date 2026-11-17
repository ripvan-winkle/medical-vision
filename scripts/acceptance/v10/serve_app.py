"""Synthetic-only V10-03 acceptance factory; never used by ordinary app."""

import json
import os
import time
from pathlib import Path

from sqlalchemy.engine import make_url

from medical_vision_api import v10_local_routes
from medical_vision_api.main import create_app

ROOT = Path(__file__).resolve().parents[3]
CONTROL = ROOT / "storage/v10/fault.json"


def create_acceptance_app():
    db = make_url(os.environ["VISION_DATABASE_URL"])
    if (db.host, db.port, db.database) != (
        "127.0.0.1",
        15556,
        "vision_app",
    ) or os.environ.get("VISION_LOCAL_HTTP") != "1":
        raise ValueError("acceptance mode requires isolated local database")
    original = v10_local_routes.retrieve_by_label

    def selected(label):
        try:
            settings = json.loads(CONTROL.read_text())
        except FileNotFoundError:
            settings = {}
        mode = settings.get("mode", "normal")
        if mode == "delay":
            time.sleep(1)
        if mode == "explanation_failure":
            raise ValueError("synthetic explanation failure")
        result = original(label)
        if label == "心影增大" and mode == "no_match":
            return {**result, "status": "no_match", "entries": []}
        if label == "心影增大" and mode == "read_failed":
            return {
                **result,
                "status": "read_failed",
                "entries": [],
                "catalog_sha256": None,
            }
        return result

    v10_local_routes.retrieve_by_label = selected
    return create_app()
