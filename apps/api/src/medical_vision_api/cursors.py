"""Bound, bounded pagination cursors; authorization is always rechecked."""

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import uuid
from datetime import datetime

from fastapi import HTTPException

_CURSOR_KEY = secrets.token_bytes(32)


def encode_cursor(value, session):
    payload = (
        base64.urlsafe_b64encode(
            json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
        )
        .decode()
        .rstrip("=")
    )
    signature = hmac.new(
        _CURSOR_KEY,
        b"medical-vision-cursor-v1:" + session.encode() + b":" + payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    return payload + "." + signature


def decode_cursor(value, kind, owner, session, scope=None):
    try:
        if not value or len(value) > 2048:
            raise ValueError("cursor")
        payload, signature = value.split(".")
        if not payload or any(
            c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
            for c in payload
        ):
            raise ValueError("cursor")
        expected = hmac.new(
            _CURSOR_KEY,
            b"medical-vision-cursor-v1:" + session.encode() + b":" + payload.encode(),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("signature")
        raw = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        obj = json.loads(raw)
        if (
            not isinstance(obj, dict)
            or obj.get("kind") != kind
            or obj.get("owner") != str(owner)
            or obj.get("scope") != scope
        ):
            raise ValueError("scope")
        if kind == "history":
            if (
                set(obj) != {"kind", "owner", "scope", "high", "after"}
                or type(obj["high"]) is not int
                or type(obj["after"]) is not int
                or not 1 <= obj["after"] <= obj["high"]
            ):
                raise ValueError("bounds")
        elif kind == "record_query":
            if (
                set(obj) != {"kind", "owner", "scope", "high", "after"}
                or not isinstance(obj["high"], str)
                or len(obj["high"]) != 32
                or type(obj["after"]) is not int
                or obj["after"] <= 0
                or obj["after"] % 20
            ):
                raise ValueError("bounds")
        elif kind == "record_snapshot":
            if set(obj) != {"kind", "owner", "scope", "high"} or not isinstance(obj["high"], str) or len(obj["high"]) != 32:
                raise ValueError("snapshot")
        else:
            if set(obj) != {"kind", "owner", "scope", "high", "after"}:
                raise ValueError("fields")
            keys = []
            for key in ("high", "after"):
                if not isinstance(obj[key], list) or len(obj[key]) != 2:
                    raise ValueError("key")
                stamp = datetime.fromisoformat(obj[key][0])
                if stamp.tzinfo is None:
                    raise ValueError("timezone")
                keys.append((stamp, uuid.UUID(obj[key][1]).int))
            if keys[1] > keys[0]:
                raise ValueError("bounds")
        return obj
    except (
        ValueError,
        TypeError,
        KeyError,
        UnicodeError,
        binascii.Error,
        json.JSONDecodeError,
    ):
        raise HTTPException(400, "分页游标无效") from None
