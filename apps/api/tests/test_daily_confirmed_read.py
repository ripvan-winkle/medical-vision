import json
import os
from types import SimpleNamespace

from medical_vision_api import daily_knowledge_ack as m
from medical_vision_api.daily_knowledge_grants import SCHEMA
from medical_vision_api.invited_learning import private_read


def test_last_confirmed_view_only_for_read_and_requires_current_scope(tmp_path, monkeypatch):
    clk = SimpleNamespace(now=1002.0)
    monkeypatch.setattr(m.time, "time", lambda: clk.now)
    source, confirmation, read_view = (tmp_path / n for n in ("daily-grants.json", "ack.json", "read.json"))

    def put(path, value, revision=None):
        path.write_text(json.dumps(value))
        path.chmod(0o600)
        if revision is not None:
            os.utime(path, ns=(revision, revision))

    binding = {
        "scope": {"actor": "a", "record": "r", "run": "run",
                  "conversation": "c", "body-revision": "body"},
        "daily_approval": {"approval_epoch": "actor-epoch", "sample_id": "sample-2"},
        "daily_scope_epoch": "scope-epoch",
    }
    entry = {
        "record": "r", "run": "run", "conversation": "c", "body_revision": "body",
        "sample_id": "sample-2", "scope_epoch": "scope-epoch",
    }

    def snap(expiry, scope=entry):
        return {"schema": SCHEMA, "actors": {"a": {
            "enabled": True, "epoch": "actor-epoch", "expires_at": expiry, "scopes": [scope],
        }}}

    stream = "7cc2b9bd-becc-4323-9a9e-9e36fd55a415"
    guard = m.DailyKnowledgeAck(m.DailyAckProfile(
        source_file=source, confirmation_file=confirmation, read_view_file=read_view,
        stream=stream, read_ttl_seconds=60, write_ttl_seconds=12,
    ), private_read)

    def approve(data, issued):
        projected = {**data, "actors": {
            a: {**row, "expires_at": min(row["expires_at"], issued + 60)} for a, row in data["actors"].items()
        }}
        ack = {"protocol": m.ACK_PROTOCOL, "stream": stream, "revision_ns": issued*10**9, "issued_at": issued,
                   "source_sha256": m.digest(data), "installed_sha256": m.digest(projected),
                   "read_lease_ceiling": issued+60, "write_fresh_until": issued+12}
        return {"schema": m.READ_VIEW_SCHEMA, "source": data, "ack": ack}

    first, newer = snap(1080), snap(1085)
    old, new = approve(first, 1000), approve(newer, 1002)
    put(source, first, old["ack"]["revision_ns"])
    put(confirmation, old["ack"])
    assert not guard.permits(binding, write=False)  # no configured committed view
    put(read_view, old)
    assert guard.permits(binding, write=False) and guard.permits(binding, write=True)

    put(source, newer, new["ack"]["revision_ns"])
    assert guard.permits(binding, write=False)
    assert not guard.permits(binding, write=True)
    put(read_view, new)
    assert guard.permits(binding, write=False)
    assert not guard.permits(binding, write=True)  # read-view never authorizes writes
    put(confirmation, new["ack"])
    assert guard.permits(binding, write=True)

    # The publisher can produce more than 32 KiB once the ACK wraps a valid authority.
    encoded = m.canonical(new)
    for size in (33_012, m.READ_VIEW_MAX_BYTES, m.READ_VIEW_MAX_BYTES + 1):
        read_view.write_bytes(encoded.ljust(size))
        assert guard.permits(binding, write=False) == (size <= m.READ_VIEW_MAX_BYTES)
        assert guard.permits(binding, write=True)
    put(read_view, new)

    for invalid in ({**new, "source": first}, {**new, "ack": {**new["ack"], "installed_sha256": "0"*64}}):
        put(read_view, invalid)
        assert not guard.permits(binding, write=False)
    read_view.write_text("{truncated")
    assert not guard.permits(binding, write=False)
    put(read_view, new)
    put(source, {"schema": SCHEMA, "actors": {}}, 1003 * 10**9)
    assert not guard.permits(binding, write=False) and not guard.permits(binding, write=True)
    put(source, snap(1086, {**entry, "scope_epoch": "replacement"}), 1004 * 10**9)
    assert not guard.permits(binding, write=False)  # old scope cannot revive even before replacement ACK
    put(source, newer, new["ack"]["revision_ns"])
    clk.now = 1014
    assert guard.permits(binding, write=False) and not guard.permits(binding, write=True)
    clk.now = 1062
    assert not guard.permits(binding, write=False) and not guard.permits(binding, write=True)
