"""Owner-scoped status plus explicitly approved knowledge snapshots only."""

import uuid

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .identity import current
from .research import get_owned

router = APIRouter(prefix="/api")


@router.get("/research-runs/{run_id}/v10-trial-explanations")
def read_trial_explanations(run_id: uuid.UUID, request: Request) -> dict:
    user = current(request)
    params = {"run": run_id, "owner": user["id"]}
    try:
        with request.app.state.engine.connect() as conn:
            get_owned(conn, run_id, user["id"])
            old_exists = conn.execute(
                text(
                    "SELECT to_regclass('public.vision_v10_explanation_trials') IS NOT NULL"
                )
            ).scalar_one()
            v2_exists = conn.execute(
                text(
                    "SELECT to_regclass('public.vision_v10_knowledge_attempts_v2') IS NOT NULL AND to_regclass('public.vision_v10_knowledge_approved_v2') IS NOT NULL"
                )
            ).scalar_one()
            rows = []
            claimed_v2 = set()
            if old_exists:
                # Never select old pending prose on the ordinary user route.
                old = (
                    conn.execute(
                        text(
                            "SELECT focus,knowledge_id,corpus_sha256,source_snapshot,result_origin,status FROM vision_v10_explanation_trials WHERE run_id=:run AND owner_id=:owner"
                        ),
                        params,
                    )
                    .mappings()
                    .all()
                )
                for item in old:
                    row = dict(item)
                    row["status"] = (
                        "legacy_unapproved"
                        if row["status"] == "pending_review"
                        else row["status"]
                    )
                    row["output_text"] = None
                    rows.append(row)
            if v2_exists:
                attempts = (
                    conn.execute(
                        text(
                            "SELECT focus,knowledge_id,scope_sha256 AS corpus_sha256,source_snapshot,status FROM vision_v10_knowledge_attempts_v2 WHERE run_id=:run AND owner_id=:owner"
                        ),
                        params,
                    )
                    .mappings()
                    .all()
                )
                for item in attempts:
                    row = dict(item)
                    claimed_v2.add(row["focus"])
                    row.update({"output_text": None, "result_origin": "trial_provider"})
                    rows = [x for x in rows if x["focus"] != row["focus"]]
                    rows.append(row)
                approved = (
                    conn.execute(
                        text(
                            "SELECT focus,knowledge_id,scope_sha256 AS corpus_sha256,source_snapshot,result_origin,knowledge_text AS output_text FROM vision_v10_knowledge_approved_v2 WHERE run_id=:run AND owner_id=:owner"
                        ),
                        params,
                    )
                    .mappings()
                    .all()
                )
                for item in approved:
                    row = dict(item)
                    claimed_v2.add(row["focus"])
                    row["status"] = "approved"
                    rows = [x for x in rows if x["focus"] != row["focus"]]
                    rows.append(row)
            can_submit = False
            submit_focus = None
            if v2_exists and getattr(
                request.app.state, "v10_knowledge_operator_v2", False
            ):
                case = conn.execute(
                    text(
                        "SELECT case_id FROM vision_v10_trial_bindings WHERE run_id=:run AND owner_id=:owner"
                    ),
                    params,
                ).scalar_one_or_none()
                focus_by_case = {
                    "V10-A04": "E2",
                    "V10-A07": "E3",
                    "V10-A10": "E4",
                    "V10-A13": "E5",
                }
                focus = focus_by_case.get(case)
                can_submit = bool(
                    focus
                    and case == getattr(request.app.state, "v10_knowledge_case", None)
                    and focus not in claimed_v2
                )
                submit_focus = focus if can_submit else None
    except SQLAlchemyError as exc:
        raise HTTPException(503, "解释记录暂不可用") from exc
    return {
        "run_id": str(run_id),
        "items": rows,
        "can_submit": can_submit,
        "submit_focus": submit_focus,
    }
