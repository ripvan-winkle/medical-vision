"""Persist and replay validated text while a follow-up is running."""

import asyncio
import json
from contextlib import contextmanager
from threading import Lock

from sqlalchemy import text

_subscriptions = {}
_subscription_lock = Lock()
_readers = set()


@contextmanager
def read_slot(operation, session):
    entry = (operation, session, object())
    with _subscription_lock:
        allowed = (
            len(_readers) < 12
            and sum(reader[0] == operation for reader in _readers) < 2
            and sum(reader[1] == session for reader in _readers) < 2
        )
        if allowed:
            _readers.add(entry)
    try:
        yield allowed
    finally:
        if allowed:
            with _subscription_lock:
                _readers.discard(entry)


@contextmanager
def subscribe(operation):
    signal = asyncio.Event()
    entry = (asyncio.get_running_loop(), signal)
    with _subscription_lock:
        _subscriptions.setdefault(operation, set()).add(entry)
    try:
        yield signal
    finally:
        with _subscription_lock:
            entries = _subscriptions[operation]
            entries.discard(entry)
            if not entries:
                del _subscriptions[operation]


def wake_subscribers(operation):
    with _subscription_lock:
        entries = tuple(_subscriptions.get(operation, ()))
    for loop, signal in entries:
        try:
            loop.call_soon_threadsafe(signal.set)
        except RuntimeError:
            pass


def write_preview(conn, turn, preview):
    conn.execute(text("""
        UPDATE vision_followup_turns
        SET generation = COALESCE(generation, '{}'::jsonb) || CAST(:preview AS jsonb)
        WHERE id=:turn AND status='pending' AND NOT deleted AND superseded_by IS NULL
    """), {"turn": turn, "preview": json.dumps({"stream_preview": preview}, ensure_ascii=False)})


def event(payload):
    return "data: " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n\n"
