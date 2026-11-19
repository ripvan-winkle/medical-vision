"""Offline local source links are not rewritten model citations or approval."""

import copy

import pytest

from medical_vision_api.run_contract import evidence_items
from medical_vision_api.sample_learning import for_registered_sample
from medical_vision_api.sample_provenance import REGISTERED_SAMPLE_HASHES
from medical_vision_api.v19_grounded_contract import (
    CASES,
    MODEL_VERSION,
    build_payload,
    digest,
)
from medical_vision_api.v19_safe_check import derive_explicit_source_links


def fixture(case="V19-N02"):
    sid = CASES[case]["sample_id"]
    payload = build_payload(
        CASES[case]["question"],
        evidence_items([0.1, 0.2, 0.3, 0.4, 0.5]),
        for_registered_sample(sid, *REGISTERED_SAMPLE_HASHES[sid]),
        model_version=MODEL_VERSION,
    )
    snapshot = {
        "payload": payload,
        "sample": {"frozen": "other snapshot fields also bound"},
    }
    scope = {"owner_id": "owner", "run_id": "run", "body_key": "machine:v1"}
    return snapshot, scope


def derive(text, refs=None, case="V19-N02"):
    snapshot, scope = fixture(case)
    return derive_explicit_source_links(
        text,
        refs if refs is not None else ["E4"],
        snapshot,
        record_scope=scope,
        requested_scope=scope,
        snapshot_digest=digest(snapshot),
    )


def test_preserves_model_refs_and_adds_only_explicit_missing_s1():
    result = derive("E4是研究数值。S1是数据集标签；核对S1。")
    assert result["model_refs"] == ["E4"]
    assert result["derived_links"] == [
        {
            "reference": "S1",
            "source_kind": "sample_source",
            "origin": "application-derived",
        }
    ]
    assert result["kind"] == "application-derived-explicit-source-links"
    assert "approved" not in result and "answer" not in result


@pytest.mark.parametrize(
    "text",
    [
        "E4是研究数值，原始数据集标签是胸膜增厚。",
        "未知S9、K4、E99。",
        "S10 S1x xS1 S1_foo https://example.test/S1 S1.json",
    ],
)
def test_no_implicit_or_unknown_links(text):
    assert derive(text)["derived_links"] == []


def test_only_sent_knowledge_can_be_linked():
    result = derive("请核对K1、S1与E1。", ["E1"], case="V19-N08")
    assert [r["reference"] for r in result["derived_links"]] == ["K1", "S1"]
    assert derive("请核对K1。")["derived_links"] == []


@pytest.mark.parametrize("key", ["owner_id", "run_id", "body_key"])
def test_cross_scope_is_rejected(key):
    snapshot, scope = fixture()
    requested = {**scope, key: "different"}
    with pytest.raises(ValueError, match="source_scope_mismatch"):
        derive_explicit_source_links(
            "S1",
            ["E4"],
            snapshot,
            record_scope=scope,
            requested_scope=requested,
            snapshot_digest=digest(snapshot),
        )


@pytest.mark.parametrize("change", ["payload", "other_snapshot_field", "digest"])
def test_full_snapshot_digest_is_required(change):
    snapshot, scope = fixture()
    expected = digest(snapshot)
    if change == "payload":
        snapshot["payload"]["evidence"][0]["score"] = 0.9
    elif change == "other_snapshot_field":
        snapshot["sample"]["frozen"] = "changed"
    else:
        expected = "0" * 64
    with pytest.raises(ValueError, match="source_snapshot_mismatch"):
        derive_explicit_source_links(
            "S1",
            ["E4"],
            snapshot,
            record_scope=scope,
            requested_scope=scope,
            snapshot_digest=expected,
        )


def test_invalid_sent_source_table_rejected_even_with_matching_digest():
    snapshot, scope = fixture()
    snapshot["payload"]["knowledge"] = [{"reference": "K9", "excerpt": "unapproved"}]
    with pytest.raises(ValueError, match="sent_source_table_invalid"):
        derive_explicit_source_links(
            "K9",
            ["E4"],
            snapshot,
            record_scope=scope,
            requested_scope=scope,
            snapshot_digest=digest(snapshot),
        )


def test_inputs_and_duplicate_model_refs_remain_unchanged():
    snapshot, scope = fixture()
    refs = ["E4", "E4"]
    before = copy.deepcopy((snapshot, scope, refs))
    result = derive_explicit_source_links(
        "S1",
        ["E4", "E4"],
        snapshot,
        record_scope=scope,
        requested_scope=scope,
        snapshot_digest=digest(snapshot),
    )
    assert (snapshot, scope, refs) == before
    assert result["model_refs"] == refs
    result["record_scope"]["owner_id"] = "changed"
    assert scope["owner_id"] == "owner"


def replay_fixture():
    import hashlib

    from medical_vision_api.v19_safe_check import reviewed_history_replay

    snapshot, scope = fixture()
    response = {
        "answer": "E4是研究数值，请核对S1。",
        "references": ["E4"],
        "next_step": {"action": "open_evidence", "reference": "E4"},
    }
    frozen = {
        "attempt_id": "synthetic-attempt",
        "status": "failed",
        "scope": scope,
        "source_snapshot": snapshot,
        "snapshot_digest": digest(snapshot),
        "diagnostic": {
            "response": response,
            "envelope_sha256": "a" * 64,
            "private_extra": "must not leak",
        },
    }
    report = (
        "synthetic-attempt "
        + digest(response)
        + " "
        + "a" * 64
        + " Independent material-semantic conclusion: PASS"
    ).encode()
    binding = {
        "kind": "qa-reviewed-history-binding-v1",
        "attempt_id": frozen["attempt_id"],
        "scope": scope,
        "input_digest": digest(frozen),
        "snapshot_digest": digest(snapshot),
        "response_digest": digest(response),
        "envelope_digest": "a" * 64,
        "qa_report_digest": hashlib.sha256(report).hexdigest(),
        "conclusion": "material_semantic_pass_offline_only",
    }
    kwargs = {
        "requested_scope": scope,
        "attempt_id": frozen["attempt_id"],
        "record_status": "failed",
    }
    return reviewed_history_replay, frozen, binding, report, kwargs


def test_reviewed_replay_only_projects_whitelisted_material():
    import json

    fn, frozen, binding, report, kwargs = replay_fixture()
    before = copy.deepcopy(frozen)
    result = fn(frozen, binding, report, **kwargs)
    assert result["kind"] == "independently_reviewed_history_replay"
    assert result["answer"]["references"] == ["E4"]
    assert result["derived_links"][0]["reference"] == "S1"
    assert result["model_refs"] == ["E4"]
    assert "private_extra" not in json.dumps(result)
    assert (
        result["review_status"] == "offline_material_semantic_pass_not_online_approval"
    )
    assert frozen == before and frozen["status"] == "failed"


@pytest.mark.parametrize(
    "change",
    [
        "pending",
        "approved",
        "attempt",
        "owner",
        "run",
        "body",
        "qa_changed",
        "unreviewed",
        "input_changed",
        "snapshot",
        "response",
        "envelope",
    ],
)
def test_reviewed_replay_mismatch_never_attaches(change):
    fn, frozen, binding, report, kwargs = replay_fixture()
    if change in ("pending", "approved"):
        kwargs["record_status"] = change
    elif change == "attempt":
        kwargs["attempt_id"] = "other"
    elif change in ("owner", "run", "body"):
        key = {"owner": "owner_id", "run": "run_id", "body": "body_key"}[change]
        kwargs["requested_scope"] = {**kwargs["requested_scope"], key: "other"}
    elif change == "qa_changed":
        report += b"changed"
    elif change == "unreviewed":
        binding["conclusion"] = "pending"
    elif change == "input_changed":
        frozen["diagnostic"]["response"]["answer"] = "tampered"
    else:
        binding[
            {
                "snapshot": "snapshot_digest",
                "response": "response_digest",
                "envelope": "envelope_digest",
            }[change]
        ] = "0" * 64
    assert fn(frozen, binding, report, **kwargs) is None
