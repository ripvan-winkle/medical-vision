import copy

import pytest
from fastapi import HTTPException

from medical_vision_api.review_drafts import owned_base
from medical_vision_api.run_contract import evidence_items


class Result:
    def __init__(self, value):
        self.value = value

    def mappings(self):
        return self

    def first(self):
        return self.value

    def all(self):
        return self.value


class Connection:
    def __init__(self, row, stages):
        self.row, self.stages = row, stages

    def execute(self, statement, _params):
        if "SELECT r.id,r.record_id" in str(statement):
            return Result(self.row)
        if "SELECT name,status" in str(statement):
            return Result(self.stages)
        raise AssertionError("unexpected query")


def values():
    evidence = evidence_items([0.1, None, 0.3, 0.4, 0.5])
    originals = [{**item, "text": "合成研究说明"} for item in evidence]
    row = {
        "record_id": "record",
        "status": "failed",
        "stage_status": "succeeded",
        "evidence": evidence,
        "result": {"items": originals},
    }
    stages = [
        (name, "succeeded") for name in ("prepare", "cv", "evidence", "explanation")
    ] + [("check", "failed")]
    return row, stages


def test_only_check_failure_can_use_complete_matching_originals():
    row, stages = values()
    record, base = owned_base(Connection(row, stages), "run", "owner")
    assert record == "record" and len(base) == 64


@pytest.mark.parametrize(
    "change",
    [
        "explanation_failed",
        "other_failed",
        "check_queued",
        "run_running",
        "missing",
        "label",
        "score_bool",
    ],
)
def test_unready_or_mismatched_originals_are_rejected(change):
    row, stages = values()
    row, stages = copy.deepcopy(row), list(stages)
    if change == "explanation_failed":
        row["stage_status"] = "failed"
    elif change == "other_failed":
        stages[1] = ("cv", "failed")
    elif change == "check_queued":
        stages[-1] = ("check", "queued")
    elif change == "run_running":
        row["status"] = "running"
    elif change == "missing":
        row["result"]["items"].pop()
    elif change == "label":
        row["result"]["items"][0]["label"] = "不匹配"
    elif change == "score_bool":
        row["evidence"][0]["score"] = 1
        row["result"]["items"][0]["score"] = True
    with pytest.raises(HTTPException) as error:
        owned_base(Connection(row, stages), "run", "owner")
    assert error.value.status_code == 409
