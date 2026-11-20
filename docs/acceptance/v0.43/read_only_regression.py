"""Replay the existing v0.42 sample and fixed report through read-only routes."""

import csv
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url

from medical_vision_api import followups, reports, research
from medical_vision_api.ordinary import create_ordinary_app

ROOT = Path(__file__).resolve().parents[3]
STATION = ROOT / "storage/v42-acceptance"
PAIR_EVIDENCE = STATION / "evidence"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def no_frequency(value):
    tokens = ("研究参考频率", "calibrated_probability", "reference_frequency", "calibration_artifact")
    serialized = json.dumps(value, ensure_ascii=False)
    require(not any(token in serialized for token in tokens), "unexpected formal frequency")


def read_frozen_scores():
    path = ROOT / "docs/acceptance/v0.24/SAMPLE-SCORES.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["证据编号"]: row for row in csv.DictReader(handle) if row["样例"] == "2"}


def replay():
    report_pin = json.loads((PAIR_EVIDENCE / "a4-status.json").read_text())
    pairs = json.loads((PAIR_EVIDENCE / "page-exact-rounds.json").read_text())
    browser = json.loads((PAIR_EVIDENCE / "page-browser-source.json").read_text())
    run = report_pin["run"]
    require(
        len(pairs) == 2 and all(entry["run"] == run for entry in pairs)
        and browser["runUrl"].endswith(f"/runs/{run}"),
        "v0.42 archived UI provenance",
    )
    url = make_url(os.environ["VISION_DATABASE_URL"])
    acceptance_port = int((STATION / "private/postgres-port").read_text())
    require((url.host, url.port, url.database, url.username) == (
        "127.0.0.1", acceptance_port, "vision_app", "vision_app",
    ), "requires the v0.42 isolated PostgreSQL")
    engine = create_engine(url, connect_args={"connect_timeout": 3})
    statements = []

    @event.listens_for(engine, "before_cursor_execute")
    def select_only(conn, cursor, statement, parameters, context, executemany):
        require(statement.lstrip().upper().startswith("SELECT ") and ";" not in statement
                and not executemany, "unexpected SQL outside read-only replay")
        statements.append(True)

    with engine.connect() as conn:
        owner, status = conn.execute(text("""
            SELECT r.owner_id, r.status FROM vision_research_runs r
            JOIN vision_revisions v ON v.run_id=r.id AND v.owner_id=r.owner_id
            JOIN vision_revision_checks c ON c.revision_id=v.id AND c.run_id=r.id
            WHERE r.id=:run AND v.id=:rev AND c.id=:check
        """), {"run": run, "rev": report_pin["formal_version"], "check": report_pin["check"]}).one()
        require(status == "succeeded", "expected an existing finished Run")
        persisted_pairs = conn.execute(text("""
            SELECT operation_id, status, intent.response, parent_operation_id
            FROM vision_e3_pilot_turns intent WHERE run_id=:run AND owner_id=:owner
        """), {"run": run, "owner": owner}).mappings().all()
        saved_ordinary = conn.execute(text("""
            SELECT answer, status, requested_mode FROM vision_followup_turns
            WHERE run_id=:run AND owner_id=:owner AND question=:question AND NOT deleted
            ORDER BY created_at DESC LIMIT 1
        """), {"run": run, "owner": owner, "question": "E3 分数是什么？"}).mappings().one()
    by_operation = {str(row["operation_id"]): row for row in persisted_pairs}
    first, second = (by_operation[entry["operation"]] for entry in pairs)
    require(second["parent_operation_id"] == first["operation_id"], "stored parent operation")
    for entry in pairs:
        row = by_operation[entry["operation"]]
        response = row["response"]
        require(
            row["status"] == "completed"
            and response["conversation_id"] == entry["conversation_id"]
            and response["assistant_message_id"] == entry["assistant_message_id"]
            and len(response["raw_response"]) == entry["raw_chars"]
            and sha(response["raw_response"].encode()) == response["answer_sha256"] == entry["answer_sha256"]
            and len(response["text"]) == entry["display_chars"]
            and response["literature"] == [
                {key: value for key, value in source.items() if key != "full_excerpt_chars"}
                for source in entry["sources"]
            ], "stored v0.42 turn differs from signed acceptance",
        )

    original_send = httpx.Client.send

    def dispatch_in_process(client, request, **kwargs):
        require(request.url.host == "testserver" and request.method == "GET", "unexpected network request")
        return original_send(client, request, **kwargs)

    report_path = (f"/api/research-runs/{run}/revisions/{report_pin['formal_version']}"
                   f"/report/attempts/{report_pin['check']}/snapshot")
    with (
        patch.dict(os.environ, {"VISION_E3_PILOT_CONFIG": ""}),
        patch.object(httpx.Client, "send", dispatch_in_process),
        patch.object(research, "current", return_value={"id": owner}),
        patch.object(reports, "current", return_value={"id": owner}),
        patch.object(followups, "current", return_value={"id": owner}),
    ):
        app = create_ordinary_app()
        # Tests use the ordinary route assembly without lifespan recovery or background jobs.
        app.state.engine = engine
        app.state.research_recovery_pending = False
        client = TestClient(app)
        live_route = client.get(f"/api/research-runs/{run}")
        fixed_report = client.get(report_path)
        mode = client.get(f"/api/research-runs/{run}/followup-modes")
        require(
            live_route.status_code == fixed_report.status_code == mode.status_code == 200
            and "e3_pilot" not in mode.json() and client.get(f"/api/research-runs/{run}/e3-pilot").status_code == 404,
            "ordinary route regression",
        )
        client.close()
    engine.dispose()

    live, fixed = live_route.json(), fixed_report.json()
    evidence = live["evidence"]
    source = fixed["revision"]["source"]
    scores = read_frozen_scores()
    require(
        len(scores) == len(evidence["items"]) == 5
        and source["evidence"] == evidence["items"]
        and all(evidence["model_version"] == item["模型"]
                and evidence["preprocessing_version"] == item["预处理"] for item in scores.values())
        and all(item["score"] == float(scores[item["reference"]]["原始分数"]) for item in evidence["items"]),
        "raw evidence differs from frozen all-label record",
    )
    stored = next(stage["result"] for stage in live["stages"] if stage["name"] == "explanation")
    replayed = research.run_stage("explanation", {}, {"prepare": {"synthetic": False}, "evidence": evidence})
    texts = [{"reference": item["reference"], "text": item["text"]} for item in stored["items"]]
    require(
        stored == replayed and texts == source["explanation"]["items"]
        and all("未经校准" in item["text"] for item in texts),
        "local explanation or frozen explanation differs",
    )
    raw = scores["E3"]["原始分数"]
    visible = scores["E3"]["界面四位"]
    require(
        saved_ordinary["status"] == "succeeded" and saved_ordinary["requested_mode"] == "local"
        and saved_ordinary["answer"]["references"] == ["E3"]
        and visible in saved_ordinary["answer"]["text"] and "未经校准" in saved_ordinary["answer"]["text"],
        "ordinary follow-up semantics",
    )
    require(
        fixed["check"]["status"] == report_pin["check_status"]
        and sha(fixed_report.content) == report_pin["same_report_sha256"],
        "fixed report bytes differ from v0.42",
    )
    no_frequency(live)
    no_frequency(fixed)
    return {
        "report_sha256": sha(fixed_report.content), "same_report_bytes": True,
        "all_five_raw_values_match": True, "all_five_local_explanations_match": True,
        "E3_raw_decimal_from_frozen_scores": raw, "E3_ordinary_display": visible, "formal_frequency_present": False,
        "stored_v42_turns_match": len(pairs), "archived_ui_matches_run": True,
        "external_http_requests": 0, "sql_select_statements": len(statements), "sql_write_statements": 0,
        "authentication": "fixture for the existing isolated owner; no login or lifespan",
    }


if __name__ == "__main__":
    print(json.dumps(replay(), ensure_ascii=False, sort_keys=True, indent=2))
