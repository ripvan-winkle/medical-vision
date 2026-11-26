"""Read-time checks for cached daily knowledge and its recorded consumers."""

from uuid import UUID

from sqlalchemy import text

from .vision_knowledge import MARKER


def daily_binding_readable(services, owner, run, body_key, binding):
    if not binding or "daily_approval" not in binding or not binding.get("dispatched"):
        return True
    try:
        grants = services.grants
        client = services.vision_knowledge
        scope = binding["scope"]
        approval = binding["daily_approval"]
        revision = client.body_revision(run, body_key)
        return (
            scope["actor"] == client.actor(owner)
            and scope["body-revision"] == revision
            and grants.knowledge_approval(owner, revision=revision) == {
                key: approval[key] for key in ("approval_epoch", "expires_at")
            }
            and grants.daily.authorized(binding)
            and (grants.ack is None or grants.ack.permits(binding, write=False))
        )
    except (AttributeError, OSError, ValueError, TypeError, KeyError):
        return False


def _row_grant_readable(services, owner, row):
    binding = (row.get("generation") or {}).get(MARKER)
    return daily_binding_readable(services, owner, row["run_id"], row["body_key"], binding)


def turn_readable(conn, services, owner, row):
    return _row_grant_readable(services, owner, row) and dependencies_readable(
        conn, services, owner, row.get("generation") or {}, row.get("quotes") or []
    )


def _dependencies(generation, quotes):
    sources = [quote["reference"] for quote in quotes if quote.get("kind") == "answer"]
    sources.extend(generation.get("history_turns", []))
    if previous := generation.get("daily_context_turn") or generation.get("previous_source_turn"):
        sources.append(previous)
    return sources


def _sources_readable(conn, services, owner, pending):
    visited = set()
    while pending:
        try:
            source_id = UUID(str(pending.pop()))
        except (ValueError, TypeError):
            return False
        if source_id in visited:
            continue
        visited.add(source_id)
        row = conn.execute(text("""
            SELECT run_id,body_key,generation,quotes FROM vision_followup_turns
            WHERE id=:source AND owner_id=:owner
        """), {"source": source_id, "owner": owner}).mappings().first()
        # Older grounded answers are owned and verified by their own route.
        if row:
            if not _row_grant_readable(services, owner, row):
                return False
            pending.extend(_dependencies(row["generation"] or {}, row["quotes"] or []))
    return True


def dependencies_readable(conn, services, owner, generation, quotes):
    return _sources_readable(conn, services, owner, _dependencies(generation, quotes))


def source_readable(conn, services, owner, source):
    return _sources_readable(conn, services, owner, [source])


def summary_readable(conn, services, owner, values):
    return all(
        not item.get("turn_id") or source_readable(conn, services, owner, item["turn_id"])
        for item in values
    )


def visible_summary(conn, services, owner, content):
    if not content.get("summary"):
        return content
    return {**content, "summary": [
        item for item in content["summary"] if summary_readable(conn, services, owner, [item])
    ]}
