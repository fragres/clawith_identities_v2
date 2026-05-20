"""Governance API — Audit, policies, and traceability."""

import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.security import get_current_user
from app.core.rebac import REBACEngine, write_audit
from app.database import get_db
from app.models.user import User
from app.models.governance import (
    GovernanceAuditLog,
    AgentCapability,
    REBACPolicy,
)


router = APIRouter(prefix="/governance", tags=["governance"])


# ─── Request Models ────────────────────────────────────────────────────────

class CapabilityRegisterRequest(BaseModel):
    agent_id: str
    tool_name: str
    description: str = ""


class PolicyCreateRequest(BaseModel):
    name: str
    description: str = ""
    priority: int = 0
    allowed_tools: list[str] = []
    denied_tools: list[str] = []
    tenant_id: str | None = None
    is_global: bool = False


# ─── Endpoints ──────────────────────────────────────────────────────────────

@router.get("/audit")
async def list_audit_logs(
    event_type: str | None = None,
    actor_type: str | None = None,
    decision: str | None = None,
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Admin: query governance audit logs."""
    rebac = REBACEngine(db)
    if not await rebac.is_admin(str(current_user.id)):
        raise HTTPException(403, "需要管理员权限")

    query = select(GovernanceAuditLog).order_by(GovernanceAuditLog.created_at.desc())
    if event_type:
        query = query.where(GovernanceAuditLog.event_type == event_type)
    if actor_type:
        query = query.where(GovernanceAuditLog.actor_type == actor_type)
    if decision:
        query = query.where(GovernanceAuditLog.decision == decision)

    total = ((await db.execute(select(GovernanceAuditLog)))).scalars().all()
    total_count = len(total)
    logs = ((await db.execute(query.offset(offset).limit(limit)))).scalars().all()

    return {
        "total": total_count,
        "items": [
            {
                "id": log.id,
                "event_type": log.event_type,
                "actor_type": log.actor_type,
                "actor_id": log.actor_id,
                "spiffe_id": log.spiffe_id,
                "target_type": log.target_type,
                "target_id": log.target_id,
                "decision": log.decision,
                "reason": log.reason,
                "details": log.details,
                "trace_id": log.trace_id,
                "ip_address": log.ip_address,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs
        ],
    }


@router.get("/trace/{trace_id}")
async def get_trace(trace_id: str, db=Depends(get_db)):
    """Query full trace for a governance event."""
    logs = (
        (await db.execute(
            select(GovernanceAuditLog)
            .where(GovernanceAuditLog.trace_id == trace_id)
            .order_by(GovernanceAuditLog.created_at)
        ))
    ).scalars().all()

    if not logs:
        raise HTTPException(404, "Trace 不存在")

    return {
        "trace_id": trace_id,
        "events": [
            {
                "event_type": log.event_type,
                "actor_type": log.actor_type,
                "actor_id": log.actor_id,
                "spiffe_id": log.spiffe_id,
                "target_type": log.target_type,
                "target_id": log.target_id,
                "decision": log.decision,
                "reason": log.reason,
                "details": log.details,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs
        ],
    }


@router.get("/policies")
async def list_policies(
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Admin: list all REBAC policies."""
    rebac = REBACEngine(db)
    if not await rebac.is_admin(str(current_user.id)):
        raise HTTPException(403, "需要管理员权限")

    policies = (await db.execute(select(REBACPolicy))).scalars().all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "priority": p.priority,
            "allowed_tools": p.allowed_tools_list,
            "denied_tools": p.denied_tools_list,
            "is_global": p.is_global,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in policies
    ]


@router.post("/policies")
async def create_policy(
    req: PolicyCreateRequest,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Admin: create a new REBAC policy."""
    rebac = REBACEngine(db)
    if not await rebac.is_admin(str(current_user.id)):
        raise HTTPException(403, "需要管理员权限")

    policy = REBACPolicy(
        id=f"POL-{uuid.uuid4().hex[:8]}",
        name=req.name,
        description=req.description,
        priority=req.priority,
        allowed_tools=",".join(req.allowed_tools),
        denied_tools=",".join(req.denied_tools),
        tenant_id=req.tenant_id,
        is_global=req.is_global,
    )
    db.add(policy)
    await db.commit()
    return {"status": "ok", "id": policy.id}


@router.post("/capabilities")
async def register_capability(
    req: CapabilityRegisterRequest,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Register an agent tool capability (REBAC 1st factor)."""
    rebac = REBACEngine(db)
    if not await rebac.can_manage_agent(str(current_user.id), req.agent_id):
        raise HTTPException(403, "无权限管理此 Agent")

    existing = (
        (await db.execute(
            select(AgentCapability).where(
                AgentCapability.agent_id == req.agent_id,
                AgentCapability.tool_name == req.tool_name,
            )
        ))
    ).scalar_one_or_none()

    if existing:
        existing.description = req.description
    else:
        db.add(AgentCapability(
            id=f"CAP-{uuid.uuid4().hex[:8]}",
            agent_id=req.agent_id,
            tool_name=req.tool_name,
            description=req.description,
        ))
    await db.commit()
    return {"status": "ok", "agent_id": req.agent_id, "tool_name": req.tool_name}


@router.get("/capabilities")
async def list_capabilities(
    agent_id: str | None = None,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """List agent capabilities, optionally filtered by agent."""
    rebac = REBACEngine(db)
    if not await rebac.is_admin(str(current_user.id)):
        raise HTTPException(403, "需要管理员权限")

    query = select(AgentCapability)
    if agent_id:
        query = query.where(AgentCapability.agent_id == agent_id)
    caps = ((await db.execute(query))).scalars().all()
    return [
        {
            "id": c.id,
            "agent_id": c.agent_id,
            "tool_name": c.tool_name,
            "description": c.description,
            "registered_at": c.registered_at.isoformat() if c.registered_at else None,
        }
        for c in caps
    ]
