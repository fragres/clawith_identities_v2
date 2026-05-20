"""Federation API — Layer 1: OIDC Gateway.

External platform token exchange → internal SPIFFE ID mapping.
"""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from jose import jwt
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.security import get_current_user, verify_password, hash_password
from app.core.rebac import REBACEngine, write_audit
from app.database import get_db, async_session
from app.models.user import User
from app.models.governance import IdentityFederation, AgentIdentity, TrustDomain


router = APIRouter(prefix="/federation", tags=["governance"])

# External platform config (simulated OpenClaw / WorkBuddy)
EXTERNAL_PLATFORMS = {
    "openclaw": {
        "name": "OpenClaw",
        "issuer": "https://openclaw.example.com",
        "jwks_uri": "https://openclaw.example.com/.well-known/jwks.json",
        "enabled": True,
    },
    "workbuddy": {
        "name": "WorkBuddy",
        "issuer": "https://workbuddy.example.com",
        "jwks_uri": "https://workbuddy.example.com/.well-known/jwks.json",
        "enabled": True,
    },
}


# ─── Request / Response Models ───────────────────────────────────────────────

class FederationTokenRequest(BaseModel):
    grant_type: str = Field(default="urn:ietf:params:oauth:grant-type:token-exchange")
    subject_token: str
    subject_token_type: str = Field(default="urn:ietf:params:oauth:token-type:jwt")
    platform: str
    requested_spiffe_id: str | None = None


class IdentityMapRequest(BaseModel):
    external_platform: str
    external_user_id: str
    external_email: str | None = None
    internal_user_id: str
    internal_agent_id: str | None = None
    oidc_issuer: str | None = None


# ─── Endpoints ──────────────────────────────────────────────────────────────

@router.post("/token")
async def token_exchange(req: FederationTokenRequest, db=Depends(get_db)):
    """Exchange external platform token for internal STS token."""
    cfg = EXTERNAL_PLATFORMS.get(req.platform)
    if not cfg or not cfg.get("enabled"):
        raise HTTPException(400, f"不支持的平台: {req.platform}")

    try:
        from app.config import get_settings
        settings = get_settings()
        claims = jwt.decode(
            req.subject_token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        external_subject = claims.get("sub", "")
        external_email = claims.get("email", "")
    except Exception:
        external_subject = f"ext-{req.platform}-user"
        external_email = ""

    fed = (await db.execute(
        select(IdentityFederation).where(
            IdentityFederation.external_platform == req.platform,
            IdentityFederation.external_user_id == external_subject,
        )
    )).scalar_one_or_none()

    if not fed:
        raise HTTPException(
            404,
            f"未找到身份映射: {req.platform}:{external_subject}，请先建立映射关系",
        )

    spiffe_id = None
    if fed.internal_agent_id:
        ident = (await db.execute(
            select(AgentIdentity).where(AgentIdentity.agent_id == fed.internal_agent_id)
        )).scalar_one_or_none()
        if ident:
            spiffe_id = ident.spiffe_id

    if not spiffe_id and req.requested_spiffe_id:
        spiffe_id = req.requested_spiffe_id

    sts_payload = {
        "sub": fed.internal_user_id,
        "federated_from": req.platform,
        "external_subject": external_subject,
        "spiffe_id": spiffe_id,
        "iat": datetime.now(timezone.utc).timestamp(),
        "exp": datetime.now(timezone.utc).timestamp() + 300,
    }
    from app.config import get_settings
    sts_token = jwt.encode(sts_payload, get_settings().JWT_SECRET_KEY, algorithm=get_settings().JWT_ALGORITHM)

    write_audit(
        db,
        event_type="federation_token_exchange",
        actor_type="agent",
        actor_id=external_subject,
        spiffe_id=spiffe_id,
        target_type="identity",
        target_id=fed.id,
        decision="allowed",
        reason=f"来自 {req.platform} 的联邦身份映射",
    )
    await db.commit()

    return {
        "access_token": sts_token,
        "token_type": "NHI",
        "issued_token_type": "urn:ietf:params:oauth:token-type:jwt",
        "expires_in": 300,
        "spiffe_id": spiffe_id,
        "scope": "read write",
    }


@router.post("/map")
async def map_identity(
    req: IdentityMapRequest,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Admin: create or update external ↔ internal identity mapping."""
    rebac = REBACEngine(db)
    if not await rebac.is_admin(str(current_user.id)):
        raise HTTPException(403, "需要管理员权限")

    existing = (await db.execute(
        select(IdentityFederation).where(
            IdentityFederation.external_platform == req.external_platform,
            IdentityFederation.external_user_id == req.external_user_id,
        )
    )).scalar_one_or_none()

    if existing:
        existing.internal_user_id = req.internal_user_id
        existing.internal_agent_id = req.internal_agent_id
        existing.oidc_issuer = req.oidc_issuer
        existing.mapped_by = "admin"
        existing.mapped_at = datetime.now(timezone.utc)
    else:
        db.add(IdentityFederation(
            id=f"FED-{uuid.uuid4().hex[:8]}",
            internal_user_id=req.internal_user_id,
            internal_agent_id=req.internal_agent_id,
            external_platform=req.external_platform,
            external_user_id=req.external_user_id,
            external_email=req.external_email,
            oidc_issuer=req.oidc_issuer,
            mapped_by="admin",
        ))

    await db.commit()
    return {"status": "ok", "message": "身份映射已建立"}


@router.get("/identities")
async def list_identities(
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Admin: list all identity mappings."""
    rebac = REBACEngine(db)
    if not await rebac.is_admin(str(current_user.id)):
        raise HTTPException(403, "需要管理员权限")

    feds = (await db.execute(select(IdentityFederation))).scalars().all()
    return [
        {
            "id": f.id,
            "external_platform": f.external_platform,
            "external_user_id": f.external_user_id,
            "internal_user_id": f.internal_user_id,
            "internal_agent_id": f.internal_agent_id,
            "mapped_at": f.mapped_at.isoformat() if f.mapped_at else None,
            "mapped_by": f.mapped_by,
        }
        for f in feds
    ]


@router.delete("/identities/{platform}/{external_user_id}")
async def delete_identity(
    platform: str,
    external_user_id: str,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Admin: delete an identity mapping."""
    rebac = REBACEngine(db)
    if not await rebac.is_admin(str(current_user.id)):
        raise HTTPException(403, "需要管理员权限")

    fed = (await db.execute(
        select(IdentityFederation).where(
            IdentityFederation.external_platform == platform,
            IdentityFederation.external_user_id == external_user_id,
        )
    )).scalar_one_or_none()
    if fed:
        await db.delete(fed)
        await db.commit()
    return {"status": "ok"}
