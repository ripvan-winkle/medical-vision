"""Synthetic-only v11 review station, with local fault injection."""

import json
import os
import time
from pathlib import Path

import httpx
from sqlalchemy.engine import make_url

from medical_vision_api import research
from medical_vision_api.followup_rules import answer_question
from medical_vision_api.main import create_app

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / "storage/v11-station"


def create_station():
    db = make_url(os.environ["VISION_DATABASE_URL"])
    if (db.host, db.port, db.database, db.username) != (
        "127.0.0.1",
        15582,
        "vision_app",
        "vision_app",
    ):
        raise ValueError("isolated synthetic station required")
    def no_http(self, request, **kwargs):
        raise RuntimeError("external HTTP is forbidden in v11 station")

    httpx.Client.send = no_http
    original_stage = research.run_stage

    def no_cv(name, row, prior, **kwargs):
        if name == "cv":
            raise RuntimeError("real CV forbidden in v11 station")
        return original_stage(name, row, prior, **kwargs)

    research.run_stage = no_cv

    def executor(*args):
        try:
            settings = json.loads((STATE / "fault.json").read_text())
        except FileNotFoundError:
            settings = {}
        if settings.get("mode") == "delay":
            time.sleep(3)
        if settings.get("mode") == "failure":
            raise RuntimeError("synthetic failure")
        return answer_question(*args)

    app = create_app()
    app.state.followup_executor = executor
    return app
