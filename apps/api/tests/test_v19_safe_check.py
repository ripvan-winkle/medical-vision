import copy
import json
import uuid
from datetime import UTC, datetime

import pytest
from v19_fixtures import synthetic_payload

from medical_vision_api.grounded_followups import view
from medical_vision_api.v19_grounded_contract import VERSION
from medical_vision_api.v19_grounded_service import request_digest
from medical_vision_api.v19_quality_registration import payload_digest
from medical_vision_api.v19_safe_check import project


def row(case="V19-N02"):
    payload = synthetic_payload(case, schema_repair=True)
    owner, run = str(uuid.uuid4()), str(uuid.uuid4())
    registration = {
        "case": case,
        "purpose": "targeted_schema_repair_once",
        "owner_id": owner,
        "run_id": run,
        "body_key": "machine:test",
        "payload_digest": payload_digest(payload),
        "request_digest": request_digest(payload),
        "private_authorization": "not-for-GET",
    }
    return {
        "id": uuid.uuid4(),
        "owner_id": owner,
        "run_id": run,
        "body_key": "machine:test",
        "question": payload["question"],
        "request_digest": request_digest(payload),
        "status": "rejected",
        "contract_version": VERSION,
        "error_code": None,
        "created_at": datetime.now(UTC),
        "response": {"text": "拒绝的模型因果不要发布"},
        "source_snapshot": {
            "payload": payload,
            "schema_repair": registration,
            "raw": "private",
        },
    }


@pytest.mark.parametrize("case", ["V19-N02", "V19-N03"])
def test_local_projection_strips_private_and_rejected_answer(case):
    source = row(case)
    original = copy.deepcopy(source)
    output = view(source)
    assert source == original
    assert "answer" not in output and "sources" not in output
    check = output["safe_check"]
    assert check["kind"] == "local_frozen_fact_check"
    assert set(check["sources"]) == {"evidence", "sample_source", "knowledge"}
    assert (
        check["sources"]["evidence"][0]["score"]
        == source["source_snapshot"]["payload"]["evidence"][0]["score"]
    )
    encoded = json.dumps(check)
    for banned in (
        "prior_turn",
        "private_authorization",
        "raw",
        "repair_feedback",
        "output_constraints",
        "拒绝的模型",
    ):
        assert banned not in encoded


@pytest.mark.parametrize(
    "status", ["approved", "pending_review", "inflight", "unknown"]
)
def test_other_statuses_never_get_safe_check(status):
    source = row()
    source["status"] = status
    assert project(source) is None


def test_n10_and_corrupt_binding_hidden():
    assert project(row("V19-N10")) is None
    for key, value in (
        ("owner_id", "wrong"),
        ("body_key", "wrong"),
        ("request_digest", "0" * 64),
        ("contract_version", "old"),
    ):
        source = row()
        source[key] = value
        assert project(source) is None
    source = row()
    source["source_snapshot"]["payload"]["sample_source"]["labels"][0]["meaning"] = (
        "unreviewed"
    )
    assert project(source) is None


def test_old_failure_without_repair_is_not_promoted():
    source = row()
    source["source_snapshot"].pop("schema_repair")
    assert project(source) is None


def test_jsonb_key_order_does_not_disable_exact_canonical_snapshot():
    source = row()
    source['source_snapshot']['payload'] = json.loads(json.dumps(source['source_snapshot']['payload'], sort_keys=True))
    assert project(source) is not None
