import json

from medical_vision_api.v19_grounded_service import authorized_recovery


def test_recovery_requires_explicit_exact_private_manifest(monkeypatch, tmp_path):
    binding = {
        "permit_id": "p",
        "batch_id": "b",
        "supersedes_attempt_id": "old",
        "source_snapshot_digest": "snap",
    }
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps(
            {
                "contract": "vision-v19-one-time-recovery-v1",
                "request_digest": "d",
                **binding,
            }
        )
    )
    path.chmod(0o600)
    monkeypatch.setenv("VISION_V19_RECOVERY_MANIFEST", str(path))
    monkeypatch.delenv("VISION_V19_ENABLE_REAL", raising=False)
    assert not authorized_recovery("d", binding)
    monkeypatch.setenv("VISION_V19_ENABLE_REAL", "1")
    assert authorized_recovery("d", binding)
    assert not authorized_recovery("different", binding)
    assert not authorized_recovery("d", {**binding, "permit_id": "other"})
    assert not authorized_recovery("d", {**binding, "extra": "bad"})
    path.chmod(0o644)
    assert not authorized_recovery("d", binding)


def test_recovery_quality_metadata_full_snapshot_is_not_bypassed(monkeypatch):
    import copy
    import uuid
    from unittest.mock import MagicMock

    import pytest
    from fastapi import HTTPException

    from medical_vision_api import grounded_followups as g

    owner, run, old_id, permit_id, batch = [uuid.uuid4() for _ in range(5)]
    sources = {
        "payload": {"question": "q"},
        "quality_fix": {
            "mode": "source_clarification_ordinary_reuse",
            "bound": "exact",
        },
    }
    permit = {
        "id": permit_id,
        "batch_id": batch,
        "supersedes_attempt_id": old_id,
        "request_digest": "d",
        "source_snapshot_digest": g.snapshot_digest(sources),
        "status": "authorized",
        "authorization_record": {
            "user_message_id": "approved",
            "risk_acknowledged": True,
            "local_inflight_zero_verified_at": "now",
        },
    }
    old = {
        "id": old_id,
        "owner_id": owner,
        "run_id": run,
        "body_key": "key",
        "status": "unknown",
        "question": "q",
        "request_digest": "d",
        "source_snapshot": copy.deepcopy(sources),
    }

    def conn():
        c = MagicMock()

        def execute(sql, params=None):
            value = MagicMock()
            text = str(sql)
            if "recovery_permits WHERE id" in text:
                value.mappings.return_value.first.return_value = permit
            elif "followups WHERE id" in text:
                value.mappings.return_value.one.return_value = old
            else:
                value.mappings.return_value.first.return_value = None
                value.first.return_value = None
            return value

        c.execute.side_effect = execute
        return c

    monkeypatch.setattr(g, "authorized_recovery", lambda *a: True)
    result, _ = g.claim_recovery(
        conn(), owner, run, {"key": "key"}, sources, "d", permit_id, uuid.uuid4()
    )
    assert result["created"] and result["status"] == "inflight"
    for variant in (
        {"payload": sources["payload"]},
        {**sources, "quality_fix": {"bound": "tampered"}},
    ):
        with pytest.raises(HTTPException) as caught:
            g.claim_recovery(
                conn(),
                owner,
                run,
                {"key": "key"},
                variant,
                "d",
                permit_id,
                uuid.uuid4(),
            )
        assert caught.value.status_code == 409
    assert old["status"] == "unknown" and old["source_snapshot"] == sources
