import hashlib
import math

import pytest

from medical_vision_api.run_contract import (
    LABELS,
    check_explanations,
    evidence_items,
    explanation_focus,
    explanation_request,
    explanation_selection,
)


@pytest.mark.parametrize(("scores", "selected"), [
    ([0.5, 0.4, None, None, None], ["E1"]),
    ([0.5, 0.50001, 0.7, None, None], ["E2", "E3"]),
    ([None, 0.4, 0.4, 0.0, None], ["E2"]),
    ([0.8, None, 0.8, 0.6, 0.5], ["E1", "E3", "E4"]),
    ([0, 0, 0, 0, 0], ["E1"]),
    ([None, None, 0, None, None], ["E3"]),
    ([None, None, None, None, None], []),
])
def test_reading_focus_uses_unrounded_scores_in_evidence_order(scores, selected):
    assert explanation_focus(evidence_items(scores)) == selected


def test_reading_selection_exposes_strict_threshold_and_first_max_separately():
    above = math.nextafter(0.5, 1)
    items = evidence_items([0.5, above, 0.9, 0.9, None])
    assert explanation_selection(items) == {
        "threshold": 0.5, "highest_reference": "E3", "above_threshold": ["E2", "E3", "E4"],
    }
    assert explanation_selection(evidence_items([0.4, 0.4, 0, None, None])) == {
        "threshold": 0.5, "highest_reference": "E1", "above_threshold": [],
    }
    missing = evidence_items([None] * 5)
    assert explanation_selection(missing) == {
        "threshold": 0.5, "highest_reference": None, "above_threshold": [],
    }
    assert explanation_selection(missing[::-1]) is None


def test_reading_focus_distinguishes_invalid_evidence_from_missing_scores():
    items = evidence_items([None] * len(LABELS))
    assert explanation_focus(items[::-1]) is None
    assert explanation_focus([{**items[0], "score": False}, *items[1:]]) is None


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


def test_run_conflicts_locate_explicit_mentions_with_formal_receipts_unchanged():
    items = evidence_items([0.12, None, None, None, None])
    explanations = [
        {**items[0], "label": "心影增大", "score": 0.54, "text": "尺寸 0.54。心影增大。模型分数为０．５４。"},
        *[{**item, "text": "无额外数值。"} for item in items[1:]],
    ]
    codes = ("label_mismatch", "score_mismatch")
    formal = [issue for issue in check_explanations(items, explanations) if issue["code"] in codes]
    assert formal == [{"reference": "E1", "code": code} for code in codes]
    reading = [
        issue for issue in check_explanations(items, explanations, locate_conflicts=True)
        if issue["code"] in codes
    ]
    assert [(issue["code"], issue["sentence_target"]["number"]) for issue in reading] == [
        ("label_mismatch", 2), ("score_mismatch", 3),
    ]


def test_prose_score_conflict_allows_rounding_and_ignores_percentage_prose():
    items = evidence_items([0.6576123, None, None, None, None])
    explanations = [
        {**items[0], "text": "分数 0.6576。分数 66%。分数 0.54。"},
        *[{**item, "text": "无额外数值。"} for item in items[1:]],
    ]
    issues = check_explanations(items, explanations, locate_conflicts=True)
    conflicts = [issue for issue in issues if issue["code"] == "score_text_mismatch"]
    assert [(issue["reported_score"], issue["sentence_target"]["number"]) for issue in conflicts] == [
        ("0.54", 3),
    ]
