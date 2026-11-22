"""Operator-only initialization and login verification for the deployment accounts."""

import json
import os
import stat
import uuid
from pathlib import Path

import httpx
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import text

from . import identity

INITIAL_ROLES: dict[str, identity.AccountRole] = {"superadmin": "admin", "adminuser": "user"}
PASSWORD = TypeAdapter(identity.AccountPassword)


class AccountProvisioningError(RuntimeError):
    """A safe message for the deployment operator."""


def read_initial_passwords() -> dict[str, str]:
    filename = os.environ.get("VISION_INITIAL_ACCOUNTS_FILE")
    if not filename:
        raise AccountProvisioningError("请配置私有 VISION_INITIAL_ACCOUNTS_FILE 后重新执行部署")
    try:
        with Path(filename).open(encoding="utf-8") as private_file:
            info = os.fstat(private_file.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
                raise AccountProvisioningError("初始账号凭据须为仅属主可读的文件（如 0600）")
            contents = private_file.read(8193)
            if len(contents) > 8192:
                raise AccountProvisioningError("初始账号凭据文件过大")
            values = json.loads(contents)
    except (OSError, UnicodeError, ValueError):
        raise AccountProvisioningError("无法读取初始账号凭据，请恢复私有 JSON 文件后重新部署") from None
    if not isinstance(values, dict) or values.keys() - INITIAL_ROLES.keys():
        raise AccountProvisioningError("初始账号凭据应为仅含 superadmin 和 adminuser 的 JSON 对象")
    invalid = []
    passwords = {}
    for name in INITIAL_ROLES:
        try:
            passwords[name] = PASSWORD.validate_python(values.get(name), strict=True)
        except ValidationError:
            invalid.append(name)
    if invalid:
        raise AccountProvisioningError(f"请补齐有效的初始密码（6–256 字符）：{'、'.join(invalid)}")
    return passwords


def ensure_initial_accounts(conn, passwords: dict[str, str]) -> None:
    identity.lock_account_management(conn)
    rows = conn.execute(text("""
        SELECT username, role, password_hash, disabled_at
        FROM vision_users WHERE username IN ('superadmin', 'adminuser')
        ORDER BY username FOR UPDATE
    """)).mappings()
    existing = {row["username"]: row for row in rows}
    conflicts = []
    for name, role in INITIAL_ROLES.items():
        row = existing.get(name)
        if row is None:
            continue
        if row["role"] != role:
            conflicts.append(f"{name} 角色应为 {role}，请核实账号归属并修复角色")
        elif row["disabled_at"]:
            conflicts.append(f"{name} 已停用，确认后在账号管理中启用")
        elif not row["password_hash"]:
            conflicts.append(f"{name} 未设置密码，请在账号管理中重设密码")
        elif not identity.verify_password(passwords[name], row["password_hash"]):
            conflicts.append(f"{name} 密码与私有配置不符，请核对配置或在账号管理中重设密码")
        elif conn.execute(text("""
            SELECT EXISTS (
                SELECT 1 FROM vision_login_attempts
                WHERE identity_hash=:name_hash AND locked_until>now()
            )
        """), {"name_hash": identity.digest(name)}).scalar_one():
            conflicts.append(f"{name} 暂时锁定，请等待锁定到期后再执行")
    if conflicts:
        raise AccountProvisioningError("；".join(conflicts))
    for name, role in INITIAL_ROLES.items():
        if name not in existing:
            conn.execute(text("""
                INSERT INTO vision_users(id, username, role, password_hash)
                VALUES (:id, :name, :role, :password_hash)
            """), {
                "id": uuid.uuid4(), "name": name, "role": role,
                "password_hash": identity.hash_password(passwords[name]),
            })


def verify_initial_logins(passwords: dict[str, str], *, production: bool) -> None:
    origin = "https://vision.winklelabs.com" if production else "http://127.0.0.1:15173"
    base_url = "http://api:18181" if production else origin
    for name, role in INITIAL_ROLES.items():
        try:
            with httpx.Client(base_url=base_url, trust_env=False, timeout=8,
                              headers={"Origin": origin}) as client:
                result = client.post("/api/auth/login", json={"username": name, "password": passwords[name]})
                token = result.cookies.get(identity.COOKIE)
                if result.status_code != 200 or not token:
                    raise ValueError("login")
                # The production probe uses Compose's private network before HTTPS ingress opens.
                cookie = {"Cookie": f"{identity.COOKIE}={token}"}
                try:
                    current = client.get("/api/auth/me", headers=cookie)
                    account = current.json() if current.status_code == 200 else {}
                    if (not isinstance(account, dict) or account.get("username") != name
                            or account.get("role") != role):
                        raise ValueError("identity")
                finally:
                    if client.post("/api/auth/logout", headers=cookie).status_code != 200:
                        raise ValueError("logout")
        except (ValueError, httpx.HTTPError):
            raise AccountProvisioningError(f"{name} 登录验证失败，请检查账号及服务状态后重新执行部署") from None
        print(f"{name} ({role})：登录和会话身份已验证")
