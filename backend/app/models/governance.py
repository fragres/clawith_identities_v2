"""Governance models: REBAC relations, SPIFFE identity, and identity federation."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _gen_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


# ─────────────────────────────────────────────────────────────────────────────
# REBAC Relations
# ─────────────────────────────────────────────────────────────────────────────

class AgentCapability(Base):
    """REBAC 1st factor: Agent → Tool capability relation."""

    __tablename__ = "agent_capabilities"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _gen_id("CAP"))
    agent_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(String(256), default="")
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class REBACPolicy(Base):
    """REBAC 3rd factor: Policy allow/deny relations."""

    __tablename__ = "rebac_policies"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _gen_id("POL"))
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(String(512), default="")
    priority: Mapped[int] = mapped_column(default=0)
    allowed_tools: Mapped[str] = mapped_column(String(1024), default="")
    denied_tools: Mapped[str] = mapped_column(String(1024), default="")
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=True, index=True)
    is_global: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def allowed_tools_list(self) -> list[str]:
        return [t.strip() for t in self.allowed_tools.split(",") if t.strip()]

    @property
    def denied_tools_list(self) -> list[str]:
        return [t.strip() for t in self.denied_tools.split(",") if t.strip()]


# ─────────────────────────────────────────────────────────────────────────────
# SPIFFE / SVID Identity
# ─────────────────────────────────────────────────────────────────────────────

class AgentIdentity(Base):
    """REBAC 2nd/5th factor: Agent SPIFFE identity registration."""

    __tablename__ = "agent_identities"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _gen_id("AGT"))
    agent_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    spiffe_id: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    svid_cert_pem: Mapped[str] = mapped_column(Text, nullable=True)
    svid_key_pem: Mapped[str] = mapped_column(Text, nullable=True)
    client_secret_hash: Mapped[str] = mapped_column(String(256), nullable=True)
    platform: Mapped[str] = mapped_column(String(32), default="native")
    status: Mapped[str] = mapped_column(String(32), default="pending")
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)


class TrustDomain(Base):
    """SPIFFE Trust Domain configuration."""

    __tablename__ = "trust_domains"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(256), nullable=True)
    trust_bundle_pem: Mapped[str] = mapped_column(Text, nullable=True)
    is_ours: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ─────────────────────────────────────────────────────────────────────────────
# Identity Federation
# ─────────────────────────────────────────────────────────────────────────────

class IdentityFederation(Base):
    """REBAC 1st layer: Cross-platform identity mapping."""

    __tablename__ = "identity_federations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _gen_id("FED"))
    internal_user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    internal_agent_id: Mapped[str] = mapped_column(String(36), nullable=True)
    external_platform: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    external_user_id: Mapped[str] = mapped_column(String(256), nullable=False)
    external_email: Mapped[str] = mapped_column(String(256), nullable=True)
    oidc_issuer: Mapped[str] = mapped_column(String(256), nullable=True)
    mapped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    mapped_by: Mapped[str] = mapped_column(String(32), default="admin")


# ─────────────────────────────────────────────────────────────────────────────
# Governance Audit
# ─────────────────────────────────────────────────────────────────────────────

class GovernanceAuditLog(Base):
    """REBAC audit trail for all governance decisions."""

    __tablename__ = "governance_audit_logs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _gen_id("AUD"))
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(36), nullable=True)
    spiffe_id: Mapped[str] = mapped_column(String(256), nullable=True)
    target_type: Mapped[str] = mapped_column(String(32), nullable=True)
    target_id: Mapped[str] = mapped_column(String(36), nullable=True)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(String(512), nullable=True)
    details: Mapped[str] = mapped_column(String(2048), nullable=True)
    trace_id: Mapped[str] = mapped_column(String(32), nullable=True, index=True)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
