"""Identity endpoints: opaque sessions, one-time enrollment, and explicit origin."""

import base64
import hashlib
import hmac
import os
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

router = APIRouter(prefix="/api")
COOKIE = "vision_session"
ITERATIONS = 600_000
DUMMY = "pbkdf2$600000$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=1, max_length=256)


class InviteRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    role: str


class SetupRequest(BaseModel):
    code: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=6, max_length=256)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    result = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2${ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(result).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        kind, count, salt, expected = stored.split("$")
        if kind != "pbkdf2" or int(count) != ITERATIONS:
            return False
        result = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), base64.b64decode(salt), ITERATIONS
        )
        return hmac.compare_digest(result, base64.b64decode(expected))
    except (ValueError, TypeError):
        return False


def valid_trusted_origin(origin: str, local: str) -> bool:
    """Require an explicit same-origin site; HTTP only on configured loopback."""
    if local not in ("", "0", "1") or not origin or origin != origin.strip():
        return False
    try:
        parts = urlsplit(origin)
        port = parts.port
        if (parts.path or parts.query or parts.fragment or not parts.hostname
            or parts.username is not None or parts.password is not None
            or any(c.isspace() for c in origin) or "?" in origin or "#" in origin
            or "\\" in origin or parts.netloc.endswith(":")):
            return False
        if parts.scheme == "https":
            # Preserve production HTTPS support without admitting URL components.
            return local != "1" and (port is None or 1 <= port <= 65535)
        return (
            local == "1" and parts.scheme == "http"
            and parts.hostname == "127.0.0.1" and port is not None
            and 1 <= port <= 65535 and parts.netloc == f"127.0.0.1:{port}"
        )
    except ValueError:
        return False


def require_origin(request: Request) -> None:
    origin = os.environ.get("VISION_TRUSTED_ORIGIN", "")
    if not valid_trusted_origin(origin, os.environ.get("VISION_LOCAL_HTTP", "")) or request.headers.get("origin") != origin:
        raise HTTPException(403, "请求来源无效")


def current(request: Request) -> dict:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "请登录")
    try:
        with request.app.state.engine.connect() as conn:
            row = (
                conn.execute(
                    text(
                        "SELECT u.id,u.username,u.role,s.expires_at FROM vision_sessions s JOIN vision_users u ON u.id=s.user_id WHERE s.token_hash=:token AND s.expires_at>now() AND to_jsonb(u)->>'disabled_at' IS NULL"
                    ),
                    {"token": digest(token)},
                )
                .mappings()
                .first()
            )
            if not row:
                raise HTTPException(401, "请登录")
            return dict(row)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc


def admin(request: Request) -> dict:
    user = current(request)
    if user["role"] != "admin":
        raise HTTPException(403, "无权访问")
    return user


@router.post("/auth/login")
def login(body: Credentials, request: Request, response: Response) -> dict:
    require_origin(request)
    key = digest(body.username.casefold())
    try:
        with request.app.state.engine.begin() as conn:
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {"key": key},
            )
            attempt = (
                conn.execute(
                    text(
                        "SELECT failures,locked_until,updated_at FROM vision_login_attempts WHERE identity_hash=:key"
                    ),
                    {"key": key},
                )
                .mappings()
                .first()
            )
            row = (
                conn.execute(
                    text(
                        "SELECT id,username,role,password_hash,to_jsonb(u)->>'disabled_at' AS disabled_at FROM vision_users u WHERE username=:name FOR UPDATE"
                    ),
                    {"name": body.username},
                )
                .mappings()
                .first()
            )
            valid = verify_password(
                body.password,
                row["password_hash"] if row and row["password_hash"] else DUMMY,
            )
            valid = bool(valid and row and not row["disabled_at"])
            locked = bool(
                attempt
                and attempt["locked_until"]
                and attempt["locked_until"] > datetime.now(UTC)
            )
            if not valid and not locked:
                previous = (
                    attempt["failures"]
                    if attempt
                    and attempt["updated_at"]
                    > datetime.now(UTC) - timedelta(minutes=15)
                    and not attempt["locked_until"]
                    else 0
                )
                failures = min(previous + 1, 5)
                until = (
                    datetime.now(UTC) + timedelta(minutes=15) if failures >= 5 else None
                )
                conn.execute(
                    text(
                        "INSERT INTO vision_login_attempts VALUES (:key,:failures,:until,now()) ON CONFLICT(identity_hash) DO UPDATE SET failures=:failures,locked_until=:until,updated_at=now()"
                    ),
                    {"key": key, "failures": failures, "until": until},
                )
            elif not locked:
                conn.execute(
                    text("DELETE FROM vision_login_attempts WHERE identity_hash=:key"),
                    {"key": key},
                )
                old = request.cookies.get(COOKIE)
                if old:
                    conn.execute(
                        text("DELETE FROM vision_sessions WHERE token_hash=:token"),
                        {"token": digest(old)},
                    )
                token = secrets.token_urlsafe(32)
                expires = datetime.now(UTC) + timedelta(days=7)
                conn.execute(
                    text("INSERT INTO vision_sessions VALUES (:token,:uid,:expiry)"),
                    {"token": digest(token), "uid": row["id"], "expiry": expires},
                )
        if not valid or locked:
            raise HTTPException(401, "用户名或密码无效")
        response.set_cookie(
            COOKIE,
            token,
            httponly=True,
            secure=os.environ.get("VISION_LOCAL_HTTP") != "1",
            samesite="lax",
            path="/",
            max_age=604800,
        )
        return {
            "id": str(row["id"]),
            "username": row["username"],
            "role": row["role"],
            "expires_at": expires.isoformat(),
        }
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc


@router.get("/auth/me")
def me(request: Request) -> dict:
    user = current(request)
    user["id"] = str(user["id"])
    return user


@router.get("/auth/settings")
def account_settings(request: Request) -> dict:
    user = me(request)
    return {**user, "status": "active"}


@router.post("/auth/logout")
def logout(request: Request, response: Response) -> dict:
    require_origin(request)
    try:
        with request.app.state.engine.begin() as conn:
            conn.execute(
                text("DELETE FROM vision_sessions WHERE token_hash=:token"),
                {"token": digest(request.cookies.get(COOKIE, ""))},
            )
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc
    response.delete_cookie(
        COOKIE,
        path="/",
        httponly=True,
        samesite="lax",
        secure=os.environ.get("VISION_LOCAL_HTTP") != "1",
    )
    return {"status": "ok"}


@router.get("/users")
def users(request: Request) -> list:
    admin(request)
    try:
        with request.app.state.engine.connect() as conn:
            rows = (
                conn.execute(
                    text(
                        "SELECT id,username,role,(password_hash IS NOT NULL AND to_jsonb(u)->>'disabled_at' IS NULL) AS active,to_jsonb(u)->>'disabled_at' AS disabled_at FROM vision_users u ORDER BY created_at,id"
                    )
                )
                .mappings()
                .all()
            )
            return [
                {
                    "id": str(r["id"]),
                    "username": r["username"],
                    "role": r["role"],
                    "active": r["active"],
                    "state": "disabled" if r["disabled_at"] else "active" if r["active"] else "pending",
                }
                for r in rows
            ]
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc


@router.post("/users/{user_id}/disable")
def disable_user(user_id: uuid.UUID, request: Request) -> dict:
    require_origin(request)
    actor = admin(request)
    if actor["id"] == user_id:
        raise HTTPException(409, "不能停用当前管理员账号")
    try:
        with request.app.state.engine.begin() as conn:
            rows = conn.execute(text("""
                SELECT id,role,to_jsonb(u)->>'disabled_at' AS disabled_at
                FROM vision_users u WHERE id IN (:actor,:target) ORDER BY id FOR UPDATE
            """), {"actor": actor["id"],"target": user_id}).mappings().all()
            locked = {row["id"]: row for row in rows}
            operator = locked.get(actor["id"])
            if not operator or operator["role"] != "admin" or operator["disabled_at"] or not conn.execute(
                text("""
                    SELECT token_hash FROM vision_sessions
                    WHERE token_hash=:token AND user_id=:actor AND expires_at>now() FOR SHARE
                """),
                {"token": digest(request.cookies.get(COOKIE, "")), "actor": actor["id"]},
            ).scalar_one_or_none():
                raise HTTPException(401, "请重新登录")
            target = locked.get(user_id)
            if not target:
                raise HTTPException(404, "账号不存在")
            changed = not target["disabled_at"]
            if changed:
                conn.execute(text("""
                    UPDATE vision_users SET disabled_at=now() WHERE id=:id
                """), {"id": user_id})
            sessions = conn.execute(text("DELETE FROM vision_sessions WHERE user_id=:id"), {"id": user_id})
            conn.execute(text("DELETE FROM vision_invites WHERE user_id=:id"), {"id": user_id})
            return {"id": str(user_id), "state": "disabled", "changed": changed, "revoked_sessions": sessions.rowcount}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "停用失败，未提交账号和会话改动") from exc


@router.post("/users/invite")
def invite(body: InviteRequest, request: Request) -> dict:
    require_origin(request)
    admin(request)
    if body.role not in ("admin", "user"):
        raise HTTPException(422, "角色无效")
    code = secrets.token_urlsafe(32)
    try:
        with request.app.state.engine.begin() as conn:
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:name,0))"),
                {"name": body.username},
            )
            row = (
                conn.execute(
                    text(
                        "SELECT id,role,password_hash,to_jsonb(u)->>'disabled_at' AS disabled_at FROM vision_users u WHERE username=:name FOR UPDATE"
                    ),
                    {"name": body.username},
                )
                .mappings()
                .first()
            )
            if row and (row["disabled_at"] or row["password_hash"] is not None or row["role"] != body.role):
                raise HTTPException(409, "账号无法开通")
            uid = row["id"] if row else uuid.uuid4()
            if not row:
                conn.execute(
                    text(
                        "INSERT INTO vision_users(id,username,role) VALUES (:id,:name,:role)"
                    ),
                    {"id": uid, "name": body.username, "role": body.role},
                )
            conn.execute(
                text(
                    "INSERT INTO vision_invites VALUES (:id,:token,:expires) ON CONFLICT(user_id) DO UPDATE SET token_hash=:token,expires_at=:expires"
                ),
                {
                    "id": uid,
                    "token": digest(code),
                    "expires": datetime.now(UTC) + timedelta(hours=24),
                },
            )
        return {"code": code, "expires_in_seconds": 86400}
    except (SQLAlchemyError, IntegrityError) as exc:
        raise HTTPException(503, "服务暂不可用") from exc


@router.post("/auth/setup")
def setup(body: SetupRequest, request: Request) -> dict:
    require_origin(request)
    try:
        with request.app.state.engine.begin() as conn:
            name = conn.execute(
                text(
                    "SELECT u.username FROM vision_invites i JOIN vision_users u ON u.id=i.user_id WHERE i.token_hash=:token"
                ),
                {"token": digest(body.code)},
            ).scalar_one_or_none()
            if not name:
                raise HTTPException(400, "设置码无效或已过期")
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:name,0))"),
                {"name": name},
            )
            user_id = conn.execute(
                text("""
                    SELECT id FROM vision_users u
                    WHERE username=:name AND password_hash IS NULL
                      AND to_jsonb(u)->>'disabled_at' IS NULL
                    FOR UPDATE
                """),
                {"name": name},
            ).scalar_one_or_none()
            if user_id is None:
                raise HTTPException(400, "设置码无效或已过期")
            row = conn.execute(
                text(
                    "DELETE FROM vision_invites WHERE user_id=:id AND token_hash=:token AND expires_at>now() RETURNING user_id"
                ),
                {"id": user_id, "token": digest(body.code)},
            ).first()
            if not row:
                raise HTTPException(400, "设置码无效或已过期")
            result = conn.execute(
                text(
                    "UPDATE vision_users u SET password_hash=:password WHERE id=:id AND password_hash IS NULL AND to_jsonb(u)->>'disabled_at' IS NULL"
                ),
                {"password": hash_password(body.password), "id": row[0]},
            )
            if result.rowcount != 1:
                raise HTTPException(400, "设置码无效或已过期")
        return {"status": "ok"}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc
