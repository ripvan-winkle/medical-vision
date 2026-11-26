"""Identity endpoints for sessions and administrator-managed accounts."""

import base64
import hashlib
import hmac
import os
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

router = APIRouter(prefix="/api")
COOKIE = "vision_session"
ITERATIONS = 600_000
DUMMY = "pbkdf2$600000$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
AccountUsername = Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")]
AccountPassword = Annotated[str, Field(min_length=6, max_length=256)]
AccountRole = Literal["admin", "user"]


class Credentials(BaseModel):
    username: AccountUsername
    password: str = Field(min_length=1, max_length=256)


class PasswordChange(BaseModel):
    password: AccountPassword


class AccountCreate(PasswordChange):
    username: AccountUsername
    role: AccountRole


def lock_account_management(conn) -> None:
    conn.execute(text("SELECT pg_advisory_xact_lock(4905101)"))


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


def public_account(row) -> dict:
    state = "pending" if not row["has_password"] else "disabled" if row["disabled_at"] else "active"
    return {
        "id": str(row["id"]),
        "username": row["username"],
        "role": row["role"],
        "state": state,
        "active": state == "active",
        "has_password": row["has_password"],
    }


def lock_account_change(conn, actor_id, request: Request, target_id=None):
    lock_account_management(conn)
    rows = conn.execute(text("""
        SELECT id,username,role,password_hash IS NOT NULL AS has_password,disabled_at
        FROM vision_users WHERE id IN (:actor,:target) ORDER BY id FOR UPDATE
    """), {"actor": actor_id, "target": target_id or actor_id}).mappings().all()
    accounts = {row["id"]: row for row in rows}
    operator = accounts.get(actor_id)
    if (not operator or operator["role"] != "admin" or not operator["has_password"]
            or operator["disabled_at"] or not conn.execute(text("""
                SELECT token_hash FROM vision_sessions
                WHERE token_hash=:token AND user_id=:actor AND expires_at>statement_timestamp() FOR SHARE
            """), {"token": digest(request.cookies.get(COOKIE, "")), "actor": actor_id}).scalar_one_or_none()):
        raise HTTPException(401, "请重新登录")
    if target_id is not None and target_id not in accounts:
        raise HTTPException(404, "账号不存在")
    return accounts.get(target_id)


def clear_login_limit(conn, username):
    conn.execute(text("DELETE FROM vision_login_attempts WHERE identity_hash=:key"), {"key": digest(username.casefold())})


def revoke_sessions(conn, user_id):
    return conn.execute(text("DELETE FROM vision_sessions WHERE user_id=:id"), {"id": user_id}).rowcount


@router.get("/users")
def users(request: Request) -> list:
    admin(request)
    try:
        with request.app.state.engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT id,username,role,password_hash IS NOT NULL AS has_password,disabled_at
                FROM vision_users ORDER BY created_at,id
            """)).mappings()
            return [public_account(row) for row in rows]
    except SQLAlchemyError as exc:
        raise HTTPException(503, "服务暂不可用") from exc


@router.post("/users", status_code=201)
def create_user(body: AccountCreate, request: Request) -> dict:
    require_origin(request)
    actor = admin(request)
    password = hash_password(body.password)
    try:
        with request.app.state.engine.begin() as conn:
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {"key": digest(body.username.casefold())},
            )
            lock_account_change(conn, actor["id"], request)
            row = conn.execute(text("""
                INSERT INTO vision_users(id,username,role,password_hash)
                VALUES (:id,:username,:role,:password)
                ON CONFLICT (username) DO NOTHING
                RETURNING id,username,role,true AS has_password,disabled_at
            """), {"id": uuid.uuid4(), "username": body.username, "role": body.role, "password": password}).mappings().first()
            if not row:
                raise HTTPException(409, "用户名已存在，请在账号列表中管理原账号")
            clear_login_limit(conn, body.username)
            return public_account(row)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "新增账号未确认，请查询账号列表") from exc


@router.post("/users/{user_id}/disable")
def disable_user(user_id: uuid.UUID, request: Request) -> dict:
    require_origin(request)
    actor = admin(request)
    if actor["id"] == user_id:
        raise HTTPException(409, "不能停用当前管理员账号")
    try:
        with request.app.state.engine.begin() as conn:
            target = lock_account_change(conn, actor["id"], request, user_id)
            changed = not target["disabled_at"]
            if changed:
                if target["role"] == "admin" and not conn.execute(text("""
                    SELECT EXISTS(SELECT 1 FROM vision_users
                    WHERE id<>:id AND role='admin' AND password_hash IS NOT NULL AND disabled_at IS NULL)
                """), {"id": user_id}).scalar_one():
                    raise HTTPException(409, "至少保留一个可登录的管理员")
                conn.execute(text("UPDATE vision_users SET disabled_at=now() WHERE id=:id"), {"id": user_id})
            services = getattr(request.app.state, "generation_services", None)
            daily = getattr(services.grants, "daily", None) if services else None
            if daily and services.vision_knowledge:
                try:
                    daily.revoke(services.vision_knowledge.actor(user_id))
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    raise HTTPException(503, "知识增强撤权未确认，请重新核对账号状态") from exc
            sessions = revoke_sessions(conn, user_id)
            return {"id": str(user_id), "state": "disabled", "changed": changed, "revoked_sessions": sessions}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "停用未确认，请重新读取账号列表") from exc


@router.post("/users/{user_id}/enable")
def enable_user(user_id: uuid.UUID, request: Request) -> dict:
    require_origin(request)
    actor = admin(request)
    try:
        with request.app.state.engine.begin() as conn:
            target = lock_account_change(conn, actor["id"], request, user_id)
            if not target["has_password"]:
                raise HTTPException(409, "请先为该账号设置密码")
            if target["disabled_at"]:
                conn.execute(text("UPDATE vision_users SET disabled_at=NULL WHERE id=:id"), {"id": user_id})
                clear_login_limit(conn, target["username"])
            return public_account({**target, "disabled_at": None})
    except SQLAlchemyError as exc:
        raise HTTPException(503, "启用未确认，请重新读取账号列表") from exc


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: uuid.UUID, body: PasswordChange, request: Request) -> dict:
    require_origin(request)
    actor = admin(request)
    password = hash_password(body.password)
    try:
        with request.app.state.engine.begin() as conn:
            target = lock_account_change(conn, actor["id"], request, user_id)
            conn.execute(
                text("UPDATE vision_users SET password_hash=:password WHERE id=:id"),
                {"id": user_id, "password": password},
            )
            clear_login_limit(conn, target["username"])
            return {**public_account({**target, "has_password": True}), "revoked_sessions": revoke_sessions(conn, user_id)}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "重设密码未确认，请核对该账号的登录状态") from exc
