"""Synthetic patient-level eligibility and blinded labels."""

import pytest
from e3_audit import audit, frozen_pool


def roster(person, image, split="development"):
    return {"source": "NIH", "patient_id": person, "image": image, "split": split}


def reading(person, image, reader, finding, role="primary"):
    return {"source": "NIH", "patient_id": person, "image": image, "reader": reader, "role": role, "finding": finding}


def fixture():
    rows = {}
    for patient in "12345678":
        rows[f"{patient}-0.png"] = {
            "Patient ID": patient, "Follow-up #": "0", "Patient Age": "50", "View Position": "PA",
        }
    rows["1-1.png"] = {**rows["1-0.png"], "Follow-up #": "1"}
    return rows


def test_frozen_pool_excludes_all_films_of_one_patient():
    rows = fixture()
    eligible, indexes, exposure = frozen_pool(rows, set(rows), {"4"}, count=3)
    assert "4-0.png" not in eligible
    assert "1-1.png" in eligible and "1-1.png" not in indexes
    assert len(indexes) == 7 and len(exposure) == 3
    assert frozen_pool(dict(reversed(list(rows.items()))), set(rows), {"4"}, count=3)[2] == exposure


def test_patient_flow_and_reference_labels():
    rows = fixture()
    population = [
        roster("1", "1-1.png"), roster("1", "1-0.png"), roster("1", "1-0.png"), roster("2", "2-0.png"),
        roster("3", "3-0.png"), roster("3", "not-linked.png", "test"), roster("4", "4-0.png"),
        roster("5", "5-0.png", "test"), roster("6", "6-0.png"), roster("7", "7-0.png", "test"),
        roster("8", "8-0.png"), roster("8", "invalid.png"),
    ]
    dev = [
        reading("1", "1-0.png", "a", "positive"), reading("1", "1-0.png", "a", "positive"),
        reading("1", "1-0.png", "b", "positive"), reading("1", "1-1.png", "a", "negative"),
        reading("2", "2-0.png", "a", "negative"), reading("2", "2-0.png", "b", "positive"),
        reading("2", "2-0.png", "c", "negative", "adjudicator"), reading("6", "6-0.png", "a", "positive"),
    ]
    test = [
        reading("5", "5-0.png", "a", "negative"), reading("5", "5-0.png", "b", "positive"),
        reading("7", "7-0.png", "a", "negative"), reading("7", "7-0.png", "b", "negative"),
    ]
    protocol = "two_independent_adjudication"
    result = audit(rows, set(rows), {"4"}, population, dev + test, protocol, "custodian")
    assert result["patient_flow"] == {
        "additional_same_patient_roster_images": 1, "development_test_overlap_patients": 1,
        "duplicate_reading_rows": 1, "duplicate_roster_rows": 1, "historically_exposed_patients": 1,
        "linked_unique_patients": 8, "reader_disagreement": 2, "readings_outside_selected_index": 1,
        "resolved_by_adjudication": 1, "roster_rows": 12, "unknown_or_unlinked_roster_rows": 2,
        "unlinked_patients": 1,
    }
    assert result["splits"]["development"]["reference"] == {
        "positive": 1, "negative": 1, "indeterminate": 0, "missing": 1,
    }
    assert result["splits"]["test"]["reference"] == {"positive": 0, "negative": 1, "indeterminate": 1, "missing": 0}
    assert result["splits"]["development"]["additional_minimum"] == {"positive": 199, "negative": 199}
    blinded = audit(rows, set(rows), {"4"}, population, dev, protocol, "development")
    assert all(value is None for value in blinded["splits"]["test"]["reference"].values())
    with pytest.raises(ValueError, match="custodian"):
        audit(rows, set(rows), {"4"}, population, dev + test, protocol, "development")


def test_missing_input_unknown_protocol_and_designated_majority():
    rows = fixture()
    population = [roster("1", "1-0.png"), roster("2", "2-0.png")]
    readings = [
        reading("1", "1-0.png", "a", "positive"), reading("1", "1-0.png", "b", "positive"),
        reading("1", "1-0.png", "c", "indeterminate"), reading("2", "2-0.png", "a", "negative"),
        reading("2", "2-0.png", "a", "positive"), reading("2", "2-0.png", "b", "negative"),
        reading("2", "2-0.png", "c", "negative"),
    ]
    for readings_input, protocol in [(None, "designated_three_majority"), (readings, "unknown")]:
        result = audit(rows, set(rows), set(), population, readings_input, protocol, "development")
        assert all(value is None for value in result["splits"]["development"]["reference"].values())
    known = audit(rows, set(rows), set(), population, readings, "designated_three_majority", "development")
    assert known["splits"]["development"]["reference"] == {
        "positive": 1, "negative": 0, "indeterminate": 1, "missing": 0,
    }
    assert known["patient_flow"]["conflicting_reader_rows"] == 1
