import json
import uuid
from unittest.mock import MagicMock

from medical_vision_api import grounded_followups as g
from medical_vision_api.v19_quality_registration import payload_digest, registration


def fixture_manifest(tmp_path, monkeypatch):
    owner, run, source, batch = [uuid.uuid4() for _ in range(4)]
    payload = {"question": g.CASES["V19-N01"]["question"]}
    item = {
        "request_digest": "a" * 64,
        "owner_id": str(owner),
        "run_id": str(run),
        "body_key": "key",
        "case": "V19-N01",
        "purpose": "minimal_evidence_routing_correction",
        "payload_digest": payload_digest(payload),
    }
    manifest = {
        "contract": "vision-v19-grounded-followup-v4",
        "batch_id": str(batch),
        "source_rejected_delivery_id": str(source),
        "source_response_digest": "b" * 64,
        "source_v2_attempt_id": str(uuid.uuid4()),
        "source_v2_response_digest": "b" * 64,
        "source_v3_attempt_id": str(uuid.uuid4()),
        "source_v3_response_digest": "b" * 64,
        "requests": [item],
    }
    p = tmp_path / "manifest"
    p.write_text(json.dumps(manifest))
    p.chmod(0o600)
    monkeypatch.setenv("VISION_V19_APPROVED_MANIFEST", str(p))
    return p, manifest, owner, run, payload


def test_quality_registry_scope_and_rejected_source(tmp_path, monkeypatch):
    _p, _m, owner, run, payload = fixture_manifest(tmp_path, monkeypatch)
    c = MagicMock()
    row = {
        "status": "rejected",
        "response_digest": "b" * 64,
        "owner_id": owner,
        "provider_http": 200,
    }
    row.update(
        contract_version="vision-v19-grounded-followup-v2",
        source_snapshot={
            "quality_fix": {
                "source_rejected_delivery_id": _m["source_rejected_delivery_id"],
                "source_response_digest": "b" * 64,
            }
        },
    )

    def execute(_query, params):
        result = MagicMock()
        selected = row
        if str(params["id"]) == _m["source_v3_attempt_id"]:
            selected = {
                **row,
                "contract_version": "vision-v19-grounded-followup-v3",
                "source_snapshot": {
                    "quality_fix": {
                        k: _m[k]
                        for k in (
                            "source_rejected_delivery_id",
                            "source_response_digest",
                            "source_v2_attempt_id",
                            "source_v2_response_digest",
                        )
                    }
                },
            }
        result.mappings.return_value.first.return_value = selected
        return result

    c.execute.side_effect = execute
    assert (
        g.quality_registration(c, owner, run, "key", "a" * 64, {"payload": payload})[
            "case"
        ]
        == "V19-N01"
    )
    assert (
        g.quality_registration(
            c, uuid.uuid4(), run, "key", "a" * 64, {"payload": payload}
        )
        is None
    )
    assert (
        g.quality_registration(c, owner, run, "other", "a" * 64, {"payload": payload})
        is None
    )
    assert (
        g.quality_registration(
            c, owner, run, "key", "a" * 64, {"payload": {"question": "different"}}
        )
        is None
    )
    row["status"] = "pending_review"
    assert (
        g.quality_registration(c, owner, run, "key", "a" * 64, {"payload": payload})
        is None
    )
    row["status"] = "rejected"
    row["response_digest"] = "c" * 64
    assert (
        g.quality_registration(c, owner, run, "key", "a" * 64, {"payload": payload})
        is None
    )


def test_legacy_permit_or_wrong_purpose_cannot_authorize_v2(tmp_path, monkeypatch):
    p, m, *_ = fixture_manifest(tmp_path, monkeypatch)
    assert registration("a" * 64)
    m["requests"][0]["purpose"] = "retry_until_success"
    p.write_text(json.dumps(m))
    assert registration("a" * 64) is None
    p.write_text(
        json.dumps(
            {
                "contract": "vision-v19-grounded-followup-v1",
                "allowed_request_digests": ["a" * 64],
            }
        )
    )
    assert registration("a" * 64) is None


def source_manifest(tmp_path, monkeypatch):
    from medical_vision_api.v19_grounded_contract import SOURCE_CLARIFICATIONS
    from medical_vision_api.v19_quality_registration import SOURCE_CLARIFICATION_PROOF

    owner, run, first = [uuid.uuid4() for _ in range(3)]
    response = {
        "text": "E4是研究输出。",
        "references": ["E4", "S1"],
        "next_step": {"action": "open_evidence", "reference": "E4"},
    }
    payload = {
        "question": g.CASES["V19-N02"]["question"],
        "source_clarification": SOURCE_CLARIFICATIONS["V19-N02"],
        "prior_turn": {
            "question": g.CASES["V19-N01"]["question"],
            "answer": response["text"],
            "references": response["references"],
        },
    }
    item = {
        **SOURCE_CLARIFICATION_PROOF,
        "request_digest": SOURCE_CLARIFICATION_PROOF["private_request_digest"],
        "payload_digest": payload_digest(payload),
        "owner_id": str(owner),
        "run_id": str(run),
        "body_key": "key",
        "case": "V19-N02",
        "purpose": "ordinary_cross_time_n01_n02_reuse",
        "source_n01_attempt_id": str(first),
        "source_n01_response_digest": payload_digest(response),
    }
    manifest = {
        "contract": g.CONTRACT,
        "mode": "source_clarification_ordinary_reuse",
        "batch_id": str(uuid.uuid4()),
        "requests": [item],
    }
    p = tmp_path / "source-manifest"
    p.write_text(json.dumps(manifest))
    p.chmod(0o600)
    monkeypatch.setenv("VISION_V19_APPROVED_MANIFEST", str(p))
    row = {
        "question": g.CASES["V19-N01"]["question"],
        "response": response,
        "response_digest": payload_digest(response),
        "status": "approved",
        "provider_http": 200,
        "owner_id": owner,
        "run_id": run,
        "body_key": "key",
        "contract_version": g.CONTRACT,
    }
    conn = MagicMock()
    conn.execute.return_value.mappings.return_value.first.return_value = row
    return p, manifest, owner, run, payload, row, conn


def test_source_manifest_binds_ordinary_approved_n01_and_prior(tmp_path, monkeypatch):
    p, m, owner, run, payload, _row, conn = source_manifest(tmp_path, monkeypatch)
    digest = m["requests"][0]["request_digest"]
    assert registration(digest)["purpose"] == "ordinary_cross_time_n01_n02_reuse"
    assert g.quality_registration(conn, owner, run, "key", digest, {"payload": payload})
    assert "vision_grounded_followups" in str(conn.execute.call_args.args[0])
    assert (
        str(conn.execute.call_args.args[1]["id"])
        == m["requests"][0]["source_n01_attempt_id"]
    )
    p.chmod(0o644)
    assert registration(digest) is None


def test_source_manifest_does_not_repurpose_or_expand_batch(tmp_path, monkeypatch):
    import copy

    p, m, *_ = source_manifest(tmp_path, monkeypatch)
    digest = m["requests"][0]["request_digest"]
    changes = [
        ("case", "V19-N03"),
        ("purpose", "first_v4_semantic_evaluation"),
        ("private_envelope_digest", "a" * 64),
        ("private_projection_digest", "a" * 64),
        ("private_request_digest", "a" * 64),
        ("request_digest", "a" * 64),
        ("source_n01_attempt_id", "bad"),
        ("payload_digest", "bad"),
    ]
    for key, value in changes:
        bad = copy.deepcopy(m)
        bad["requests"][0][key] = value
        p.write_text(json.dumps(bad))
        assert registration(digest) is None
    for bad in ({**m, "requests": m["requests"] * 2}, {**m, "extra": True}):
        p.write_text(json.dumps(bad))
        assert registration(digest) is None


def test_source_registration_rejects_source_scope_or_prior_mutation(
    tmp_path, monkeypatch
):
    import copy

    p, m, owner, run, payload, row, conn = source_manifest(tmp_path, monkeypatch)
    digest = m["requests"][0]["request_digest"]
    for key, value in [
        ("status", "pending_review"),
        ("provider_http", 400),
        ("contract_version", "vision-v19-grounded-followup-v3"),
        ("owner_id", uuid.uuid4()),
        ("run_id", uuid.uuid4()),
        ("body_key", "other"),
        ("response_digest", "a" * 64),
        ("question", "other"),
        ("response", {"text": "tampered"}),
    ]:
        conn.execute.return_value.mappings.return_value.first.return_value = {
            **row,
            key: value,
        }
        assert (
            g.quality_registration(
                conn, owner, run, "key", digest, {"payload": payload}
            )
            is None
        )
    conn.execute.return_value.mappings.return_value.first.return_value = row
    changed = copy.deepcopy(payload)
    changed["prior_turn"]["answer"] = "wrong"
    # Recompute manifest payload binding to prove independently enforced prior.
    m["requests"][0]["payload_digest"] = payload_digest(changed)
    p.write_text(json.dumps(m))
    assert (
        g.quality_registration(conn, owner, run, "key", digest, {"payload": changed})
        is None
    )


def test_prepare_selects_clarification_only_when_bound_registration_valid(monkeypatch):
    from medical_vision_api import v19_quality_registration as registry

    owner, run = uuid.uuid4(), uuid.uuid4()
    scope = {
        "source_snapshot": {
            "source_kind": "sample",
            "input_sha256": "fake",
            "is_synthetic": False,
        },
        "key": "key",
        "evidence": [],
        "model": "model",
    }
    monkeypatch.setattr(g, "context", lambda *a: scope)
    monkeypatch.setattr(g, "for_sample_input", lambda *a: {"sample": "local"})
    conn = MagicMock()
    conn.execute.return_value.mappings.return_value.first.return_value = {
        "question": g.CASES["V19-N01"]["question"],
        "response": {"text": "approved prior", "references": ["E4", "S1"]},
    }
    calls = []

    def build(question, evidence, sample, **kwargs):
        calls.append(kwargs)
        return {
            "question": question,
            "knowledge": [],
            **(
                {"source_clarification": True}
                if kwargs.get("source_clarification")
                else {}
            ),
        }

    monkeypatch.setattr(g, "build_payload", build)
    monkeypatch.setattr(
        g, "request_digest", lambda p: "new" if "source_clarification" in p else "old"
    )
    monkeypatch.setattr(registry, "registration", lambda d: None)
    assert (
        g.prepare(conn, run, owner, "machine", g.CASES["V19-N02"]["question"])[2]
        == "old"
    )
    assert len(calls) == 1
    monkeypatch.setattr(
        registry,
        "registration",
        lambda d: {"mode": "source_clarification_ordinary_reuse"},
    )
    monkeypatch.setattr(g, "quality_registration", lambda *a: None)
    assert (
        g.prepare(conn, run, owner, "machine", g.CASES["V19-N02"]["question"])[2]
        == "old"
    )
    monkeypatch.setattr(g, "quality_registration", lambda *a: {"bound": True})
    assert (
        g.prepare(conn, run, owner, "machine", g.CASES["V19-N02"]["question"])[2]
        == "new"
    )
    assert g.prepare(conn, run, owner, "machine", g.CASES["V19-N02"]["question"])[1][
        "quality_fix"
    ] == {"bound": True}
    assert calls[-1]["previous"] == {
        "question": g.CASES["V19-N01"]["question"],
        "text": "approved prior",
        "references": ["E4", "S1"],
        "approved": True,
    }
    assert (
        g.prepare(conn, run, owner, "machine", g.CASES["V19-N03"]["question"])[2]
        == "old"
    )
