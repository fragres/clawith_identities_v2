"""SPIFFE API — Layer 2: Agent Identity Registration and SVID Issuance.

Agents register in the SPIFFE trust domain and receive SVIDs (x.509 / JWT-SVID).
"""

import uuid
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.x509.oid import NameOID
from fastapi import APIRouter, Depends, HTTPException
from jose import jwt
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, verify_password_async, hash_password_async
from app.core.rebac import REBACEngine, write_audit
from app.database import get_db
from app.models.user import User
from app.models.governance import AgentCapability, AgentIdentity, TrustDomain


router = APIRouter(prefix="/spiffe", tags=["governance"])


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _generate_spiffe_id(agent_id: str) -> str:
    return f"spiffe://assa-pro/agent/{agent_id}"


def _generate_key_pair() -> tuple[str, str]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem.decode(), public_pem.decode()


def _generate_selfsigned_cert(spiffe_id: str) -> str:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "CN"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "ASSA Pro"),
        x509.NameAttribute(NameOID.COMMON_NAME, spiffe_id),
    ])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.now(timezone.utc))
        .not_valid_after(datetime.now(timezone.utc) + timedelta(hours=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.UniformResourceIdentifier(spiffe_id)]),
            critical=False,
        )
        .sign(private_key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM).decode()


def _make_jwt(payload: dict) -> str:
    from app.config import get_settings
    settings = get_settings()
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


# ─── Request / Response Models ───────────────────────────────────────────────

class SPIFFERegisterRequest(BaseModel):
    agent_id: str
    platform: str = "native"


class SVIDRequest(BaseModel):
    agent_identity_id: str
    svid_type: str = Field(default="jwt")
    client_secret: str


# ─── Endpoints ──────────────────────────────────────────────────────────────

@router.post("/register")
async def register_spiffe(
    req: SPIFFERegisterRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Register an agent in the SPIFFE trust domain and allocate a SPIFFE ID."""
    rebac = REBACEngine(db)
    if not await rebac.can_manage_agent(str(current_user.id), req.agent_id):
        raise HTTPException(403, "无权限管理此 Agent")

    existing = (await db.execute(
        select(AgentIdentity).where(AgentIdentity.agent_id == req.agent_id)
    )).scalar_one_or_none()
    if existing:
        return {
            "agent_identity_id": existing.id,
            "spiffe_id": existing.spiffe_id,
            "status": existing.status,
            "registered_at": existing.registered_at.isoformat() if existing.registered_at else None,
        }

    spiffe_id = _generate_spiffe_id(req.agent_id)
    client_secret = f"sk_{uuid.uuid4().hex}"
    client_hash = await hash_password_async(client_secret)

    identity = AgentIdentity(
        id=f"AGT-{uuid.uuid4().hex[:8]}",
        agent_id=req.agent_id,
        spiffe_id=spiffe_id,
        client_secret_hash=client_hash,
        platform=req.platform,
        status="pending",
    )
    db.add(identity)
    await db.commit()

    write_audit(
        db,
        event_type="agent_register",
        actor_type="user",
        actor_id=str(current_user.id),
        spiffe_id=spiffe_id,
        target_type="agent",
        target_id=req.agent_id,
        decision="allowed",
        reason=f"Agent 注册到 SPIFFE 域: {spiffe_id}",
        trace_id=f"TRC-{uuid.uuid4().hex[:8]}",
    )
    await db.commit()

    return {
        "agent_identity_id": identity.id,
        "spiffe_id": spiffe_id,
        "client_secret": client_secret,
        "status": "pending",
        "registered_at": identity.registered_at.isoformat(),
        "next_step": "等待管理员审核通过后，Agent 可申请 SVID",
    }


async def _auto_register_capabilities(db: AsyncSession, agent_id: str) -> list[dict]:
    """Auto-create AgentCapability entries from Agent's bound tools (AgentTool -> Tool).

    Called when an agent identity is approved. This bridges the gap between:
      - AgentTool (runtime MCP binding — auto-created at agent creation)
      - AgentCapability (REBAC Factor 1 white-list — must be explicitly declared)

    Without this, an approved agent would have zero AgentCapability entries,
    causing REBAC Factor 1 to reject all tool calls.
    """
    from app.models.tool import AgentTool, Tool

    tool_result = await db.execute(
        select(Tool.name, Tool.display_name)
        .join(AgentTool, AgentTool.tool_id == Tool.id)
        .where(AgentTool.agent_id == uuid.UUID(agent_id), AgentTool.enabled == True)
    )
    tools = tool_result.all()

    registered = []
    for tool_name, tool_display in tools:
        existing = await db.execute(
            select(AgentCapability).where(
                AgentCapability.agent_id == agent_id,
                AgentCapability.tool_name == tool_name,
            )
        )
        if existing.scalar_one_or_none():
            continue
        cap = AgentCapability(
            id=f"CAP-{uuid.uuid4().hex[:8]}",
            agent_id=agent_id,
            tool_name=tool_name,
            description=tool_display or "",
        )
        db.add(cap)
        registered.append({"tool_name": tool_name, "display_name": tool_display})

    if registered:
        await db.flush()
    return registered


@router.post("/approve/{agent_identity_id}")
async def approve_spiffe(
    agent_identity_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Admin: approve an agent SPIFFE identity.

    On approval, AgentCapability entries are auto-created from the agent's
    bound tools (AgentTool -> Tool) so that REBAC Factor 1 (capability
    check) will not block all tool calls immediately after approval.
    Administrators can still fine-tune capabilities via the GovernanceDashboard.
    """
    rebac = REBACEngine(db)
    if not await rebac.is_admin(str(current_user.id)):
        raise HTTPException(403, "需要管理员权限")

    identity = (await db.execute(
        select(AgentIdentity).where(AgentIdentity.id == agent_identity_id)
    )).scalar_one_or_none()
    if not identity:
        raise HTTPException(404, "Agent 身份不存在")

    identity.status = "active"
    identity.last_verified_at = datetime.now(timezone.utc)

    auto_caps = await _auto_register_capabilities(db, identity.agent_id)

    await db.commit()

    write_audit(
        db,
        event_type="agent_approve",
        actor_type="user",
        actor_id=str(current_user.id),
        spiffe_id=identity.spiffe_id,
        target_type="agent",
        target_id=identity.agent_id,
        decision="allowed",
        reason=f"Agent SPIFFE 身份审核通过: {identity.spiffe_id}",
        trace_id=f"TRC-{uuid.uuid4().hex[:8]}",
    )
    await db.commit()
    return {
        "status": "active",
        "spiffe_id": identity.spiffe_id,
        "auto_capabilities": auto_caps,
    }


@router.post("/revoke/{agent_identity_id}")
async def revoke_spiffe(
    agent_identity_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Admin: revoke an agent SPIFFE identity."""
    rebac = REBACEngine(db)
    if not await rebac.is_admin(str(current_user.id)):
        raise HTTPException(403, "需要管理员权限")

    identity = (await db.execute(
        select(AgentIdentity).where(AgentIdentity.id == agent_identity_id)
    )).scalar_one_or_none()
    if not identity:
        raise HTTPException(404, "Agent 身份不存在")

    identity.status = "revoked"
    await db.commit()

    write_audit(
        db,
        event_type="agent_revoke",
        actor_type="user",
        actor_id=str(current_user.id),
        spiffe_id=identity.spiffe_id,
        target_type="agent",
        target_id=identity.agent_id,
        decision="denied",
        reason=f"Agent SPIFFE 身份被吊销: {identity.spiffe_id}",
        trace_id=f"TRC-{uuid.uuid4().hex[:8]}",
    )
    await db.commit()
    return {"status": "revoked"}


@router.post("/svid")
async def issue_svid(req: SVIDRequest, db: AsyncSession = Depends(get_db)):
    """Issue an SVID (x.509 or JWT-SVID) for an active agent identity."""
    identity = (await db.execute(
        select(AgentIdentity).where(AgentIdentity.id == req.agent_identity_id)
    )).scalar_one_or_none()
    if not identity:
        raise HTTPException(404, "Agent 身份不存在")

    if identity.status != "active":
        raise HTTPException(403, f"Agent 身份状态为 {identity.status}，无法申请 SVID")

    if not await verify_password_async(req.client_secret, identity.client_secret_hash or ""):
        raise HTTPException(401, "客户端密钥无效")

    if req.svid_type == "x509":
        cert = _generate_selfsigned_cert(identity.spiffe_id)
        private_key, _ = _generate_key_pair()
        identity.svid_cert_pem = cert
        identity.svid_key_pem = private_key
        await db.commit()

        write_audit(
            db,
            event_type="svid_issue",
            actor_type="agent",
            actor_id=identity.agent_id,
            spiffe_id=identity.spiffe_id,
            target_type="identity",
            target_id=identity.id,
            decision="allowed",
            reason="x509 SVID 颁发",
            trace_id=f"TRC-{uuid.uuid4().hex[:8]}",
        )
        await db.commit()

        return {
            "svid_type": "x509",
            "svid": cert,
            "private_key": private_key,
            "spiffe_id": identity.spiffe_id,
            "expires_in": 3600,
        }

    jwt_payload = {
        "iss": "ASSA-SPIRE",
        "sub": identity.spiffe_id,
        "aud": "assa-pro",
        "iat": datetime.now(timezone.utc).timestamp(),
        "exp": datetime.now(timezone.utc).timestamp() + 3600,
        "svid_type": "jwt-svid",
    }
    svid_token = _make_jwt(jwt_payload)

    write_audit(
        db,
        event_type="svid_issue",
        actor_type="agent",
        actor_id=identity.agent_id,
        spiffe_id=identity.spiffe_id,
        target_type="identity",
        target_id=identity.id,
        decision="allowed",
        reason="JWT-SVID 颁发",
        trace_id=f"TRC-{uuid.uuid4().hex[:8]}",
    )
    await db.commit()

    return {
        "svid_type": "jwt",
        "svid": svid_token,
        "spiffe_id": identity.spiffe_id,
        "expires_in": 3600,
    }


@router.get("/bundle")
async def get_trust_bundle(db: AsyncSession = Depends(get_db)):
    """Return the ASSA trust bundle for verifying SVIDs."""
    td = (await db.execute(select(TrustDomain).where(TrustDomain.id == "assa-pro"))).scalar_one_or_none()
    if not td:
        return {"trust_domain": "assa-pro", "bundle": "", "message": "Trust Domain 未配置"}
    return {"trust_domain": td.id, "bundle": td.trust_bundle_pem or ""}


@router.get("/agents")
async def list_agent_identities(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Admin: list all registered agent identities."""
    rebac = REBACEngine(db)
    if not await rebac.is_admin(str(current_user.id)):
        raise HTTPException(403, "需要管理员权限")

    identities = (await db.execute(select(AgentIdentity))).scalars().all()
    return [
        {
            "id": i.id,
            "agent_id": i.agent_id,
            "spiffe_id": i.spiffe_id,
            "platform": i.platform,
            "status": i.status,
            "registered_at": i.registered_at.isoformat() if i.registered_at else None,
            "last_verified_at": i.last_verified_at.isoformat() if i.last_verified_at else None,
        }
        for i in identities
    ]
