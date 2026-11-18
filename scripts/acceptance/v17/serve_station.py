"""Synthetic-only v17 review station, with local fault injection."""

import json
import os
import time
from pathlib import Path

import httpx
from sqlalchemy.engine import make_url

from medical_vision_api import followup_knowledge, main, research
from medical_vision_api.followup_knowledge import answer_question
from medical_vision_api.main import create_app

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / "storage/v17-station"


def create_station():
    db = make_url(os.environ["VISION_DATABASE_URL"])
    if (db.host, db.port, db.database, db.username) != (
        "127.0.0.1",
        15642,
        "vision_app",
        "vision_app",
    ):
        raise ValueError("isolated synthetic station required")

    def no_http(self, request, **kwargs):
        raise RuntimeError("external HTTP is forbidden in v17 station")

    httpx.Client.send = no_http
    original_stage = research.run_stage

    def no_cv(name, row, prior, **kwargs):
        if name == "cv":
            if not prior.get("prepare", {}).get("synthetic"):
                raise RuntimeError("real CV forbidden in v17 station")
            return {"scores":[0.64,0.2,None,0.4,0.7],"model":"synthetic-v17","preprocessing":"synthetic-v17"}
        return original_stage(name, row, prior, **kwargs)

    research.run_stage = no_cv

    original_retrieval = followup_knowledge.retrieve_followup_knowledge

    def read_fault():
        try:
            return json.loads((STATE / "fault.json").read_text())
        except FileNotFoundError:
            return {}

    def retrieve(label):
        mode = read_fault().get("mode")
        if mode in ("no_match", "read_failed", "content_missing"):
            return {"status": mode, "entries": []}
        return original_retrieval(label)

    followup_knowledge.retrieve_followup_knowledge = retrieve

    def executor(*args):
        settings = read_fault()
        if settings.get("mode") == "delay":
            time.sleep(3)
        if settings.get("mode") == "failure":
            raise RuntimeError("synthetic failure")
        return answer_question(*args)

    # Queued and running rows are static test inputs, not orphaned work.
    main.recover_orphans = lambda _engine: None
    app = create_app()
    app.state.followup_executor = executor

    def read_snapshot(value):
        if read_fault().get("mode") == "snapshot_failure":
            raise OSError("synthetic snapshot failure")
        return value

    app.state.followup_snapshot_reader = read_snapshot
    return app
