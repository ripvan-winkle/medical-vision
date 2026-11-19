"""Server-side transport for the fixed, loopback Vision E3 capability."""

import hashlib
import hmac
import json
import os
import re
import stat
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import httpx

DEFAULT_PORT = 52764
WORKSPACE = "vision-chest-x-ray"
ACCESS = "/api/v1/vision-e3/access"
CHAT = "/api/v1/rag-chat"
PROTOCOL = "vision-e3-v1"
UUID_PATH = r"[0-9a-f-]{36}"


def request_bytes(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode() if payload is not None else b""


@dataclass(frozen=True)
class QueryKeys:
    bearer: str = field(repr=False)
    signature: bytes = field(repr=False)
    scope_secret: bytes = field(repr=False)
    owners: frozenset[uuid.UUID]
    port: int = DEFAULT_PORT

    def pseudonym(self, domain: str, identity: str) -> str:
        digest = hmac.digest(self.scope_secret, f"{PROTOCOL}/{domain}/{identity}".encode(), "sha256")
        return str(uuid.UUID(bytes=digest[:16], version=4))

    def bind(self, actor: str, run: uuid.UUID, body_key: str):
        return SignedQuery(self, actor, self.pseudonym("run", str(run)), hashlib.sha256(body_key.encode()).hexdigest())


def load_keys(path: Path) -> QueryKeys:
    with path.open("r", encoding="utf-8") as handle:
        mode = os.fstat(handle.fileno())
        if not stat.S_ISREG(mode.st_mode) or mode.st_mode & 0o077 or mode.st_uid != os.getuid():
            raise ValueError("E3 query configuration requires a private file owned by the backend user")
        try:
            config = json.load(handle)
            query = config["query"]
            signature = bytes.fromhex(config["actor_signing"])
            scope_secret = bytes.fromhex(config["scope_secret"])
            owners = frozenset(uuid.UUID(owner) for owner in config["owners"])
            port = config.get("port", DEFAULT_PORT)
            if not isinstance(query, str) or not re.fullmatch(r"[A-Za-z0-9._~+/=-]{20,512}", query):
                raise ValueError
            if len(signature) != 32 or len(scope_secret) != 32 or not owners or type(port) is not int or not 1 <= port <= 65535:
                raise ValueError
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ValueError("Invalid private E3 query configuration") from None
    return QueryKeys(query, signature, scope_secret, owners, port)


@dataclass(frozen=True)
class SignedQuery:
    keys: QueryKeys
    actor: str
    run: str
    body_digest: str

    def allowed(self, *, workspace_key: str, actor: str) -> bool:
        return (actor, workspace_key) == (self.actor, WORKSPACE)

    def request(self, method: str, path: str, actor: str, payload: dict | None = None) -> tuple[int, dict]:
        if actor != self.actor or not (
            (method == "GET" and (
                path == ACCESS or re.fullmatch(rf"/api/v1/chat-operations/{UUID_PATH}", path)
            )) or (method == "POST" and (
                path == CHAT or re.fullmatch(rf"/api/v1/vision-e3/operations/{UUID_PATH}/citations/verify", path)
            ))
        ):
            raise ValueError("Unexpected E3 query destination")
        raw = request_bytes(payload)
        stamp = str(int(time.time()))
        fields = "\n".join((method, path, actor, self.run, self.body_digest, stamp, hashlib.sha256(raw).hexdigest()))
        headers = {
            "Authorization": f"Bearer {self.keys.bearer}",
            "X-Vision-Actor": actor,
            "X-Vision-Run": self.run,
            "X-Vision-Binding": self.body_digest,
            "X-Vision-Time": stamp,
            "X-Vision-Signature": hmac.new(self.keys.signature, fields.encode(), "sha256").hexdigest(),
        }
        if raw:
            headers["Content-Type"] = "application/json"
        try:
            with httpx.Client(trust_env=False, follow_redirects=False, timeout=httpx.Timeout(25, connect=2)) as client:
                response = client.request(method, f"http://127.0.0.1:{self.keys.port}{path}", headers=headers, content=raw)
        except httpx.TimeoutException:
            raise TimeoutError from None
        except httpx.TransportError:
            raise ConnectionError from None
        try:
            return response.status_code, response.json()
        except ValueError:
            return response.status_code, {}
