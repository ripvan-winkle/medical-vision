"""Private assembly for ongoing, ordinary invited sample learning."""

import os
import re
import shlex
import ssl
import stat
import time
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .daily_knowledge_ack import DailyAckProfile, DailyKnowledgeAck
from .daily_knowledge_grants import DailyKnowledgeGrants
from .e3_pilot_transport import QueryKeys
from .explainer import ExplainerConfig, ExplainerError
from .research_generation import GenerationServices, QwenAdapter
from .vision_knowledge import KnowledgeClient

CONFIG_KEY = "VISION_INVITED_LEARNING_FILE"
PRODUCTION_CONFIG_KEY = "VISION_PRODUCTION_FOLLOWUPS_FILE"


class PrivateSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QwenSettings(PrivateSettings):
    base_url: str
    model: str
    api_key: SecretStr


class KnowledgeHandoff(PrivateSettings):
    query: SecretStr
    actor_signing: SecretStr
    api_loopback: str


class Invitation(PrivateSettings):
    revoked_owners_file: Path | None = None
    enrolled_owners_file: Path | None = None  # Accepted for upgrades, no longer used for access.
    qwen_env_file: Path | None = None
    knowledge_client_file: Path | None = None
    scope_secret_file: Path | None = None


class ProductionInvitation(Invitation):
    knowledge_base_url: str | None = None
    knowledge_ca_file: Path | None = None
    knowledge_approved_owners_file: Path | None = None
    knowledge_daily_grants_file: Path | None = None
    knowledge_daily_ack: DailyAckProfile | None = None


class RevokedOwners(PrivateSettings):
    owners: set[UUID] = Field(default_factory=set)


class KnowledgeOwnerApproval(PrivateSettings):
    epoch: UUID
    expires_at: int = Field(strict=True, gt=0)
    withdrawn_revisions: set[Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]] = Field(default_factory=set)


class ApprovedKnowledgeOwners(PrivateSettings):
    # A new grant uses a new epoch. Existing receipts keep their original binding.
    owners: dict[UUID, KnowledgeOwnerApproval]



def private_read(path: Path, *, max_bytes: int = 32768):
    if not path.is_absolute():
        raise ValueError
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as config:
        info = os.fstat(config.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError
        payload = config.read(max_bytes + 1)
        if len(payload) > max_bytes:
            raise ValueError
    return payload


def private_settings(path: Path, model):
    return model.model_validate_json(private_read(path))


def load_qwen_file(path: Path):
    allowed = {"VISION_EXPLAINER_BASE_URL": "base_url", "VISION_EXPLAINER_MODEL": "model",
               "VISION_EXPLAINER_API_KEY": "api_key"}
    fields = {}
    for line in private_read(path).decode().splitlines():
        name, _, value = line.strip().removeprefix("export ").partition("=")
        if name not in allowed:
            continue
        parts = shlex.split(value)
        if len(parts) != 1 or allowed[name] in fields:
            raise ValueError
        fields[allowed[name]] = parts[0]
    return QwenSettings.model_validate(fields)


def load_knowledge_file(path: Path, scope_path: Path, *, production=False):
    material = private_settings(path, KnowledgeHandoff)
    address = urlsplit(material.api_loopback)
    port = address.port
    if not port or material.api_loopback != f"http://127.0.0.1:{port}" or not 1024 <= port <= 65535:
        raise ValueError
    token = material.query.get_secret_value()
    signature = bytes.fromhex(material.actor_signing.get_secret_value())
    scope_secret = bytes.fromhex(private_read(scope_path).decode().strip())
    # The production Medical LLM signer rejects bearer tokens shorter than 32 characters.
    if (not re.fullmatch(r"[A-Za-z0-9._~+/=-]{20,512}", token) or (production and len(token) < 32)
            or len(signature) != 32 or len(scope_secret) != 32):
        raise ValueError
    return QueryKeys(token, signature, scope_secret, frozenset(), port)


class InvitedAccess:
    def __init__(self, path: Path | None):
        self.path = path

    def allows(self, owner):
        try:
            return self.path is None or UUID(str(owner)) not in private_settings(self.path, RevokedOwners).owners
        except (OSError, ValueError, TypeError):
            return False

    def permits(self, owner, run, mode, purpose, digest=None, *, consume=False):
        # Outbound content is checked and reconstructed by the follow-up route.
        # Revisit still requires the original signed scope and receipt.
        return (
            mode in ("qwen", "knowledge")
            and (purpose == "followup" or mode == "knowledge" and purpose == "revisit" and not consume)
            and self.allows(owner)
        )


class ProductionAccess(InvitedAccess):
    def __init__(self, revoked_path, approved_path, grants, ack=None, *, fixture_without_ack=False):
        super().__init__(revoked_path)
        self.approved_path = approved_path
        self.daily = grants
        self.ack = ack
        self.daily_write_ready = ack is not None or fixture_without_ack

    def knowledge_approval(self, owner, *, revision=None):
        if self.approved_path is None or self.daily is None or not self.allows(owner):
            return None
        try:
            approval = private_settings(self.approved_path, ApprovedKnowledgeOwners).owners.get(UUID(str(owner)))
            if approval is None or approval.expires_at <= int(time.time()) or revision in approval.withdrawn_revisions:
                return None
            return {"approval_epoch": str(approval.epoch), "expires_at": approval.expires_at}
        except (OSError, ValueError, TypeError):
            return None

    def permits(self, owner, run, mode, purpose, digest=None, *, consume=False):
        if mode == "knowledge" and purpose == "followup":
            return self.knowledge_approval(owner) is not None
        return super().permits(owner, run, mode, purpose, digest, consume=consume)



def load_invitation(path: Path, *, production=False, qwen_transport=None, knowledge_transport=None):
    try:
        settings = private_settings(path, ProductionInvitation if production else Invitation)
        base_url = None
        tls_context = None
        if isinstance(settings, ProductionInvitation):
            base_url = settings.knowledge_base_url
            if bool(base_url) != bool(settings.knowledge_client_file) or base_url == "":
                raise ValueError
            if base_url:
                if not re.fullmatch(r"https://[A-Za-z0-9][A-Za-z0-9.-]*(?::[0-9]{1,5})?/?", base_url):
                    raise ValueError
                if urlsplit(base_url).port == 0:
                    raise ValueError
                base_url = base_url.rstrip("/")
            if settings.knowledge_ca_file:
                if base_url is None:
                    raise ValueError
                tls_context = ssl.create_default_context(cadata=private_read(settings.knowledge_ca_file).decode("ascii"))
        if settings.revoked_owners_file:
            private_settings(settings.revoked_owners_file, RevokedOwners)
        qwen = load_qwen_file(settings.qwen_env_file) if settings.qwen_env_file else None
        qwen = QwenAdapter(ExplainerConfig(qwen.base_url, qwen.model, qwen.api_key.get_secret_value()),
                           transport=qwen_transport) if qwen else None
        if bool(settings.knowledge_client_file) != bool(settings.scope_secret_file):
            raise ValueError
        if knowledge_transport is not None and not isinstance(knowledge_transport, httpx.MockTransport):
            raise ValueError
        knowledge = None
        if settings.knowledge_client_file:
            keys = load_knowledge_file(
                settings.knowledge_client_file, settings.scope_secret_file, production=production,
            )
            knowledge = KnowledgeClient(keys, knowledge_transport, base_url=base_url, tls_context=tls_context)
        if not qwen and not knowledge:
            raise ValueError
        grants = InvitedAccess(settings.revoked_owners_file)
        if isinstance(settings, ProductionInvitation):
            approved = settings.knowledge_approved_owners_file
            path = settings.knowledge_daily_grants_file
            if (approved is None) != (path is None):
                raise ValueError
            daily = None
            if approved is not None:
                private_settings(approved, ApprovedKnowledgeOwners)
                daily = DailyKnowledgeGrants(path, private_read)
                daily.read()
            profile = settings.knowledge_daily_ack
            ack = None
            if profile is not None:
                if daily is None or not knowledge or profile.source_file.name != "daily-grants.json" or len({
                    path, profile.source_file, profile.confirmation_file,
                }) != 3 or profile.write_ttl_seconds > profile.read_ttl_seconds:
                    raise ValueError
                if profile.read_view_file is not None and (
                    not profile.read_view_file.is_absolute()
                    or profile.read_view_file in (path, profile.source_file, profile.confirmation_file)
                ):
                    raise ValueError
                ack = DailyKnowledgeAck(profile, private_read)
                ack.export.read()
            grants = ProductionAccess(settings.revoked_owners_file, approved, daily, ack,
                                      fixture_without_ack=knowledge_transport is not None)
        return GenerationServices(
            grants, qwen=qwen, vision_knowledge=knowledge,
            five_label_followups=True, private_learning_only=True,
        )
    except (OSError, ValueError, TypeError, ExplainerError):
        context = "production follow-up" if production else "invited-learning"
        raise ValueError(f"Invalid private {context} configuration") from None
