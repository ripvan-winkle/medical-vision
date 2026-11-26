"""Validate a locally delivered durable receipt from the approved snapshot publisher."""

import hashlib
import json
import time
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from .daily_knowledge_grants import SCHEMA, DailyKnowledgeGrants

ACK_PROTOCOL = "vision-grant-sync-v1-ack"
READ_VIEW_SCHEMA = "vision-grant-confirmed-read-v1"
# A source may use all 32 KiB. Its bounded ACK and JSON envelope need room too.
READ_VIEW_MAX_BYTES = 40_960
ACK_WAIT_SECONDS = 4.0
ACK_POLL_SECONDS = 0.05


class DailyAckProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_file: Path
    confirmation_file: Path
    read_view_file: Path | None = None
    stream: str = Field(pattern=r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
    read_ttl_seconds: int = Field(strict=True, ge=15, le=60)
    write_ttl_seconds: int = Field(strict=True, ge=2, le=12)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


class DailyKnowledgeAck:
    def __init__(self, profile, private_read):
        self.profile = profile
        self.private_read = private_read
        self.export = DailyKnowledgeGrants(profile.source_file, private_read)

    def wait_for_write(self, binding):
        deadline = time.monotonic() + ACK_WAIT_SECONDS
        while time.monotonic() < deadline:
            if self.permits(binding, write=True):
                return time.monotonic() < deadline
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(remaining, ACK_POLL_SECONDS))
        return False

    def _allows_scope(self, snapshot, binding, now):
        if snapshot["schema"] != SCHEMA:
            return False
        scope = binding["scope"]
        approval = binding["daily_approval"]
        actor = snapshot["actors"].get(scope["actor"])
        return bool(
            actor and actor["enabled"] is True and actor["epoch"] == approval["approval_epoch"]
            and actor["expires_at"] > now and any(
                item["scope_epoch"] == binding["daily_scope_epoch"] and item["sample_id"] == approval["sample_id"]
                and all(item[key] == scope[key.replace("_", "-")] for key in ("record", "run", "conversation", "body_revision"))
                for item in actor["scopes"]
            )
        )

    def _matches_confirmation(self, source, ack, revision):
        profile = self.profile
        if type(revision) is not int or revision <= 0:
            return False
        issued = revision // 1_000_000_000
        read_until = issued + profile.read_ttl_seconds
        projected = {actor: {**entry, "expires_at": min(entry["expires_at"], read_until)}
                     for actor, entry in source["actors"].items()}
        return ack == {
            "protocol": ACK_PROTOCOL, "stream": profile.stream, "revision_ns": revision, "issued_at": issued,
            "source_sha256": digest(source), "installed_sha256": digest({"schema": SCHEMA, "actors": projected}),
            "read_lease_ceiling": read_until, "write_fresh_until": issued + profile.write_ttl_seconds,
        }

    def _confirmed(self, source, ack, revision, binding, *, write, now):
        if type(revision) is not int or revision <= 0:
            return False
        lifetime = self.profile.write_ttl_seconds if write else self.profile.read_ttl_seconds
        issued = revision // 1_000_000_000
        return (issued <= now < issued + lifetime and self._allows_scope(source, binding, now)
                and self._matches_confirmation(source, ack, revision))

    def renewal_due(self, actors, now_ns):
        """Keep an unacknowledged frame in flight or an exact ACK available for dispatch."""
        revision = self.profile.source_file.stat().st_mtime_ns
        try:
            confirmation = json.loads(self.private_read(self.profile.confirmation_file))
        except (OSError, ValueError):
            confirmation = None
        if (self._matches_confirmation({"schema": SCHEMA, "actors": actors}, confirmation, revision)
                and confirmation["issued_at"] <= now_ns // 1_000_000_000 < confirmation["write_fresh_until"]):
            return False
        return now_ns - revision >= int(ACK_WAIT_SECONDS * 1_000_000_000)

    def permits(self, binding, *, write):
        try:
            source_path = self.profile.source_file
            revision = source_path.stat().st_mtime_ns
            current = self.export.read()
            now = time.time()
            if not self._allows_scope(current, binding, now):
                return False
            if not write and self.profile.read_view_file is not None:
                # The publisher commits both objects in one rename, after real SSH acknowledgement.
                pair = json.loads(self.private_read(self.profile.read_view_file, max_bytes=READ_VIEW_MAX_BYTES))
                if set(pair) != {"schema", "source", "ack"} or pair["schema"] != READ_VIEW_SCHEMA:
                    return False
                ack = pair["ack"]
                return self._confirmed(pair["source"], ack, ack["revision_ns"], binding, write=False, now=now)
            ack = json.loads(self.private_read(self.profile.confirmation_file))
            return source_path.stat().st_mtime_ns == revision and self._confirmed(
                current, ack, revision, binding, write=write, now=now,
            )
        except (AttributeError, OSError, TypeError, ValueError, KeyError):
            return False


def observe_approved_scopes(conn, services, *, now=None):
    """Rebuild an export from current server-owned records, without renewing any stale scope."""
    from .followups import context, owned_record, production_knowledge_approval

    grants = services.grants

    def observe(observed_at):
        issued = grants.daily.read()["actors"]
        if not issued:
            return {}
        rows = conn.execute(text("""
            SELECT DISTINCT ON (owner_id,run_id,body_key) owner_id,run_id,body_key
            FROM vision_followup_turns
            WHERE generation->'vision_knowledge' ? 'daily_approval'
              AND generation->'vision_knowledge'->'scope'->>'actor' = ANY(:actors)
            ORDER BY owner_id,run_id,body_key,created_at DESC
        """), {"actors": list(issued)}).mappings()
        observed = {}
        for row in rows:
            owner, run, key = row["owner_id"], row["run_id"], row["body_key"]
            actor_id = services.vision_knowledge.actor(owner)
            actor = issued.get(actor_id)
            account = grants.knowledge_approval(owner)
            if (not actor or not account or account["expires_at"] <= observed_at
                    or actor["enabled"] is not True or actor["epoch"] != account["approval_epoch"]):
                continue
            if not conn.execute(text("""
                SELECT EXISTS(SELECT 1 FROM vision_users WHERE id=:owner AND disabled_at IS NULL)
            """), {"owner": owner}).scalar_one():
                continue
            # A still-approved account with no live scope must remain present.
            # Omitting it from the remote snapshot retires its whole actor epoch.
            active = observed.setdefault(actor_id, {
                "enabled": True, "epoch": actor["epoch"],
                "expires_at": min(account["expires_at"], observed_at + grants.ack.profile.read_ttl_seconds),
                "scopes": [],
            })
            try:
                scope = context(conn, run, owner, "machine", lock_rows=False)
                if scope["key"] != key or not (approval := production_knowledge_approval(services, owner, run, "machine", scope)):
                    continue
                if approval["approval_epoch"] != active["epoch"] or approval["expires_at"] != account["expires_at"]:
                    raise ValueError("daily authority changed during observation")
                binding = services.vision_knowledge.scope(owner, owned_record(conn, run, owner, lock_rows=False), run, key)
            except HTTPException:
                continue
            active["scopes"].extend(
                item for item in actor["scopes"] if item["sample_id"] == approval["sample_id"]
                and all(item[key] == binding[key.replace("_", "-")]
                        for key in ("record", "run", "conversation", "body_revision"))
            )
        return observed

    scope_count = 0

    def replace(actors):
        nonlocal scope_count
        current_time_ns = time.time_ns() if now is None else int(now * 1_000_000_000)
        observed = observe(current_time_ns // 1_000_000_000)
        scope_count = sum(len(actor["scopes"]) for actor in observed.values())
        if actors == observed:
            return False
        # Only extending an unchanged grant may wait. Removals, new scopes and
        # any earlier published expiry take precedence over a pending ACK.
        pure_renewal = actors.keys() == observed.keys() and all(
            observed[actor]["expires_at"] >= entry["expires_at"]
            and observed[actor] == {**entry, "expires_at": observed[actor]["expires_at"]}
            for actor, entry in actors.items()
        )
        if pure_renewal and not grants.ack.renewal_due(actors, current_time_ns):
            return False
        actors.clear()
        actors.update(observed)
        return True

    grants.ack.export.update(replace)
    return scope_count
