import hashlib
import math

import pytest

from medical_vision_api.run_contract import (
    LABELS,
    check_explanations,
    evidence_items,
    explanation_request,
)


def test_evidence_fixed_order_missing_and_raw_precision():
    values = [0.123456789, None, 0.0, 0.4, 0.9]
    items = evidence_items(values)
    assert [item["label"] for item in items] == list(LABELS)
    assert items[0]["score"] == values[0] and items[1]["score"] is None
    assert [item["reference"] for item in items] == [f"E{i}" for i in range(1, 6)]
    for invalid in ([0.1] * 4, [math.nan] * 5, [1.1] * 5):
        with pytest.raises(ValueError):
            evidence_items(invalid)


def test_explanation_payload_minimal_and_check_conflicts():
    items = evidence_items([0.123456789, None, 0.0, 0.4, 0.9])
    payload = explanation_request(items)
    assert set(payload) == {"evidence"}
    assert all(
        set(item) == {"reference", "label", "score"} for item in payload["evidence"]
    )
    explanations = [
        {
            "reference": i["reference"],
            "label": i["label"],
            "score": i["score"],
            "text": "仅为测试替身",
        }
        for i in items
    ]
    assert check_explanations(items, explanations) == []
    explanations[0]["score"] = 0.5
    explanations[1]["reference"] = "E1"
    issues = check_explanations(items, explanations)
    assert {"score_mismatch", "duplicate_reference", "missing_reference"} <= {
        issue["code"] for issue in issues
    }


def test_explanation_prose_numbers_are_flagged_for_review():
    items = evidence_items([0.123456789, 0.2, None, 0.4, 0.9])
    text = [
        "模型分数 0.123。",
        "评分为０．２",
        "无额外数值。",
        "分数约40%",
        "建议二次检查",
    ]
    explanations = [
        {**item, "text": prose} for item, prose in zip(items, text, strict=True)
    ]
    issues = check_explanations(items, explanations)
    assert {i["reference"] for i in issues if i["code"] == "numeric_text_review"} == {
        "E1",
        "E2",
        "E4",
        "E5",
    }


def test_numeric_targets_bind_to_the_frozen_body_and_sentence_number():
    items = evidence_items([0.12, 0.2, None, 0.6576123, 0.9])
    body = "  《保留这段描述。》\r\n保留这段描述，分数 0.6576。\n保留这段描述。"
    explanations = [{**item, "text": body if item["reference"] == "E4" else "无额外数值。"} for item in items]
    assert check_explanations(items, explanations) == [{
        "code": "numeric_text_review",
        "reference": "E4",
        "sentence_target": {
            "number": 2,
            "text": "保留这段描述，分数 0.6576。",
            "body_sha256": hashlib.sha256(body.encode()).hexdigest(),
        },
    }]
