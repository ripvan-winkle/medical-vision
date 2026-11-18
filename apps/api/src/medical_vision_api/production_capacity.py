"""PostgreSQL-backed admission and execution fence for production runs."""

import os
from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy import text

ADMISSION_KEY = 76153281001
EXECUTION_KEY = 76153281002


def capacity() -> int | None:
    raw = os.environ.get("VISION_RUN_CAPACITY", "")
    if not raw:
        return None  # Preserve existing local behavior; production factory requires it.
    if not raw.isdecimal() or not 1 <= int(raw) <= 16:
        raise ValueError("VISION_RUN_CAPACITY must be 1..16")
    return int(raw)


def admit(conn) -> None:
    limit = capacity()
    if limit is None:
        return
    conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": ADMISSION_KEY})
    count = conn.execute(
        text(
            "SELECT count(*) FROM vision_research_runs WHERE status IN ('queued','running')"
        )
    ).scalar_one()
    if count >= limit:
        raise HTTPException(
            status_code=429,
            detail="研究运行繁忙，请稍后重试",
            headers={"Retry-After": "30"},
        )


@contextmanager
def execution_slot(engine):
    if capacity() is None:
        yield
        return
    # Session lock enforces exactly one running pipeline across all API workers.
    # Admitted waiters are bounded by the transactional DB admission count.
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:key)"), {"key": EXECUTION_KEY})
        try:
            yield
        finally:
            conn.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": EXECUTION_KEY}
            )
