"""Publish minimal pseudonymous grants to the isolated daily knowledge reader."""

import fcntl
import json
import os
import stat
import tempfile
import time
import uuid
from pathlib import Path

SCHEMA = "vision-daily-grants-v1"
MAX_BYTES = 32768
LOCK_TIMEOUT_SECONDS = 1.0
LOCK_RETRY_SECONDS = 0.025
RUN_KEYS = ("record", "run", "conversation")
SCOPE_KEYS = (*RUN_KEYS, "body_revision", "sample_id")


class DailyKnowledgeGrants:
    def __init__(self, path: Path, private_read):
        self.path = path
        self.private_read = private_read

    def read(self):
        value = json.loads(self.private_read(self.path))
        if (type(value) is not dict or set(value) != {"schema", "actors"}
                or value["schema"] != SCHEMA or type(value["actors"]) is not dict):
            raise ValueError("invalid daily knowledge grants")
        return value

    def update(self, change):
        directory = self.path.parent
        if (not self.path.is_absolute() or directory.resolve(strict=True) != directory
                or directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077):
            raise ValueError("unsafe daily knowledge directory")
        lock_path = directory / f".{self.path.name}.lock"
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        with os.fdopen(fd, "r+b") as lock:
            info = os.fstat(lock.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ValueError("unsafe daily knowledge lock")
            deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError("daily knowledge snapshot lock unavailable") from None
                    time.sleep(min(LOCK_RETRY_SECONDS, remaining))
            before = self.read()
            actors = before["actors"]
            if not change(actors):
                return
            payload = json.dumps(before, sort_keys=True, separators=(",", ":")).encode()
            if len(payload) > MAX_BYTES:
                raise ValueError("daily knowledge snapshot is full")
            fd, staged = tempfile.mkstemp(dir=directory, prefix=f".{self.path.name}.")
            try:
                with os.fdopen(fd, "wb") as output:
                    output.write(payload)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(staged, self.path)
            finally:
                Path(staged).unlink(missing_ok=True)
            fd = os.open(directory, os.O_DIRECTORY | os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)

    def can_issue(self, actor, approval):
        current = self.read()["actors"].get(actor)
        return (current is None or current["epoch"] != approval["approval_epoch"]
                or current["enabled"] and current["expires_at"] == approval["expires_at"])

    def authorized(self, binding):
        approval = binding["daily_approval"]
        scope = binding["scope"]
        actor = self.read()["actors"].get(scope["actor"])
        if (not actor or actor["enabled"] is not True or actor["epoch"] != approval["approval_epoch"]
                or actor["expires_at"] <= int(time.time())):
            return False
        return any(
            item["scope_epoch"] == binding["daily_scope_epoch"] and item["sample_id"] == approval["sample_id"]
            and all(item[key] == scope[key.replace("_", "-")] for key in (*RUN_KEYS, "body_revision"))
            for item in actor["scopes"]
        )

    def issue(self, binding, approval, still_approved):
        actor = binding["actor"]
        scope = {"record": binding["record"], "run": binding["run"], "conversation": binding["conversation"],
                 "body_revision": binding["body-revision"], "sample_id": approval["sample_id"]}

        scope_epoch = None

        def issue_scoped(actors):
            nonlocal scope_epoch
            if not still_approved():
                raise ValueError("daily knowledge approval changed")
            previous = actors.get(actor)
            if not previous or previous["epoch"] != approval["approval_epoch"]:
                previous = actors[actor] = {"enabled": True, "epoch": approval["approval_epoch"],
                                            "expires_at": approval["expires_at"], "scopes": []}
            if not previous["enabled"] or previous["expires_at"] != approval["expires_at"]:
                raise ValueError("daily knowledge grant must be reapproved")
            existing = next((item for item in previous["scopes"] if all(item[key] == scope[key] for key in SCOPE_KEYS)), None)
            if existing:
                scope_epoch = existing["scope_epoch"]
                return False
            previous["scopes"] = [
                item for item in previous["scopes"] if any(item[key] != scope[key] for key in RUN_KEYS)
            ]
            scope_epoch = str(uuid.uuid4())
            previous["scopes"].append({**scope, "scope_epoch": scope_epoch})
            return True

        self.update(issue_scoped)
        return scope_epoch

    def withdraw(self, binding):
        """Remove one published revision after its local authority has been withdrawn."""
        match = {key: binding[key] for key in RUN_KEYS}
        match["body_revision"] = binding["body-revision"]

        def withdraw_scope(actors):
            actor = actors.get(binding["actor"])
            if actor is None:
                return False
            remaining = [
                scope for scope in actor["scopes"] if any(scope[key] != value for key, value in match.items())
            ]
            if len(remaining) == len(actor["scopes"]):
                return False
            actor["scopes"] = remaining
            return True

        self.update(withdraw_scope)

    def revoke(self, actor):
        def revoke_actor(actors):
            item = actors.get(actor)
            if not item or not item["enabled"]:
                return False
            item.update(enabled=False, scopes=[])
            return True

        self.update(revoke_actor)
