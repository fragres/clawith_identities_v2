"""REBAC Five-Factor Decision Engine.

Replaces RBAC permission checks while preserving AgentPermission compatibility.
Five-factor model:
  1. agent → has_capability → tool     (AgentCapability table)
  2. user → has_permission → tool     (User.permissions field)
  3. policy → allow/deny → tool       (REBACPolicy table)
  4. user → owns → agent              (Agent.creator_id)
  5. agent → status → active          (AgentIdentity.status)
"""

import uuid
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent, AgentPermission
from app.models.user import User
from app.models.governance import (
    AgentCapability,
    REBACPolicy,
    AgentIdentity,
    GovernanceAuditLog,
)


class REBACEngine:
    """Five-factor REBAC decision engine with AgentPermission fallback."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # ─── 1st Factor: Agent capability ──────────────────────────────────────

    async def check_capability(self, agent_id: str, tool: str) -> bool:
        """REBAC 1/5: Does the agent declare this tool capability?"""
        result = await self.db.execute(
            select(AgentCapability).where(
                AgentCapability.agent_id == agent_id,
                AgentCapability.tool_name == tool,
            )
        )
        return result.scalar_one_or_none() is not None

    # ─── 2nd Factor: User permission ──────────────────────────────────────

    async def check_user_permission(self, user_id: str, tool: str) -> bool:
        """REBAC 2/5: Does the user have this tool permission?"""
        result = await self.db.execute(select(User).where(User.id == uuid.UUID(user_id)))
        user = result.scalar_one_or_none()
        if not user:
            return False
        return tool in user.permissions_list

    # ─── 3rd Factor: Policy ──────────────────────────────────────────────

    async def check_policy(self, tool: str, tenant_id: str | None = None) -> tuple[bool, str]:
        """REBAC 3/5: Does any policy allow this tool? deny > allow."""
        query = select(REBACPolicy).where(
            or_(
                REBACPolicy.is_global == True,
                REBACPolicy.tenant_id == tenant_id,
            )
        ).order_by(REBACPolicy.priority.desc())
        result = await self.db.execute(query)
        policies = result.scalars().all()

        for pol in policies:
            denied = [t.strip() for t in (pol.denied_tools or "").split(",") if t.strip()]
            allowed = [t.strip() for t in (pol.allowed_tools or "").split(",") if t.strip()]
            if tool in denied:
                return False, f"[REBAC 3/5] 策略拒绝: {pol.name} (priority={pol.priority})"
            if tool in allowed:
                return True, f"[REBAC 3/5] 策略允许: {pol.name} (priority={pol.priority})"
        return False, "[REBAC 3/5] 无匹配策略"

    # ─── 4th Factor: Ownership ─────────────────────────────────────────────

    async def check_ownership(self, user_id: str, agent_id: str) -> bool:
        """REBAC 4/5: Does the user own this agent?"""
        result = await self.db.execute(select(Agent).where(Agent.id == uuid.UUID(agent_id)))
        agent = result.scalar_one_or_none()
        if not agent:
            return False
        if getattr(agent, "creator_id", None) and str(agent.creator_id) == user_id:
            return True
        perm_result = await self.db.execute(
            select(AgentPermission).where(
                AgentPermission.agent_id == agent.id,
                AgentPermission.scope_type == "user",
                AgentPermission.scope_id == uuid.UUID(user_id),
            )
        )
        return perm_result.scalar_one_or_none() is not None

    # ─── 5th Factor: Agent status ────────────────────────────────────────

    async def check_agent_active(self, agent_id: str) -> bool:
        """REBAC 5/5: Is the agent identity active?"""
        result = await self.db.execute(
            select(AgentIdentity).where(AgentIdentity.agent_id == agent_id)
        )
        identity = result.scalar_one_or_none()
        if not identity:
            agent_result = await self.db.execute(
                select(Agent).where(Agent.id == uuid.UUID(agent_id))
            )
            agent = agent_result.scalar_one_or_none()
            return agent is not None and getattr(agent, "status", None) in ("running", "idle")
        return getattr(identity, "status", None) == "active"

    # ─── Main decision ────────────────────────────────────────────────────

    async def decide(
        self,
        agent_id: str,
        user_id: str,
        tool: str,
        tenant_id: str | None = None,
    ) -> dict:
        """Run all five REBAC checks and return the decision."""
        cap = await self.check_capability(agent_id, tool)
        perm = await self.check_user_permission(user_id, tool)
        policy_ok, policy_reason = await self.check_policy(tool, tenant_id)
        owns = await self.check_ownership(user_id, agent_id)
        active = await self.check_agent_active(agent_id)

        allowed = cap and perm and policy_ok and owns and active

        checks = [
            f"[REBAC 1/5] Agent能力: {'✅' if cap else '❌'} {tool}",
            f"[REBAC 2/5] 用户权限: {'✅' if perm else '❌'} {tool}",
            f"[REBAC 3/5] 策略检查: {'✅' if policy_ok else '❌'} {policy_reason}",
            f"[REBAC 4/5] 所有权验证: {'✅' if owns else '❌'} user={user_id} owns agent={agent_id}",
            f"[REBAC 5/5] Agent状态: {'✅' if active else '❌'} agent={agent_id}",
        ]

        return {
            "allowed": allowed,
            "checks": checks,
            "decision_reason": " | ".join(checks),
            "model": "REBAC 5-factor relation engine",
            "requested_tool": tool,
            "agent_id": agent_id,
            "user_id": user_id,
        }

    # ─── Scope computation ────────────────────────────────────────────────

    async def compute_scopes(
        self, agent_id: str, user_id: str, tenant_id: str | None = None
    ) -> list[str]:
        """Compute final authorized scopes: caps ∩ perms ∩ allowed − denied."""
        cap_result = await self.db.execute(
            select(AgentCapability.tool_name).where(
                AgentCapability.agent_id == agent_id
            )
        )
        agent_tools = {r[0] for r in cap_result.fetchall()}

        user_result = await self.db.execute(select(User).where(User.id == uuid.UUID(user_id)))
        user = user_result.scalar_one_or_none()
        user_tools = set(user.permissions_list if user else [])

        pol_result = await self.db.execute(
            select(REBACPolicy).where(
                or_(REBACPolicy.is_global == True, REBACPolicy.tenant_id == tenant_id)
            ).order_by(REBACPolicy.priority.desc())
        )
        policy_allows: set[str] = set()
        policy_denies: set[str] = set()
        for pol in pol_result.scalars().all():
            policy_allows.update(pol.allowed_tools_list)
            policy_denies.update(pol.denied_tools_list)

        final = (agent_tools & user_tools & policy_allows) - policy_denies
        return sorted(final)

    # ─── Admin helpers ───────────────────────────────────────────────────

    async def is_admin(self, user_id: str) -> bool:
        """Check if user has admin privileges (bypasses REBAC)."""
        result = await self.db.execute(select(User).where(User.id == uuid.UUID(user_id)))
        user = result.scalar_one_or_none()
        if not user:
            return False
        if getattr(user.identity, "is_platform_admin", False):
            return True
        return user.role in ("platform_admin", "org_admin")

    async def can_manage_agent(self, user_id: str, agent_id: str) -> bool:
        """Check if user can manage (full control) this agent."""
        if await self.is_admin(user_id):
            return True
        result = await self.db.execute(select(Agent).where(Agent.id == uuid.UUID(agent_id)))
        agent = result.scalar_one_or_none()
        if not agent:
            return False
        if getattr(agent, "creator_id", None) and str(agent.creator_id) == user_id:
            return True
        perm_result = await self.db.execute(
            select(AgentPermission).where(
                AgentPermission.agent_id == agent.id,
                AgentPermission.access_level == "manage",
                AgentPermission.scope_type == "user",
                AgentPermission.scope_id == uuid.UUID(user_id),
            )
        )
        return perm_result.scalar_one_or_none() is not None


def write_audit(
    db: AsyncSession,
    event_type: str,
    actor_type: str,
    actor_id: str | None = None,
    spiffe_id: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    decision: str = "allowed",
    reason: str = "",
    details: str = "",
    trace_id: str | None = None,
    ip_address: str | None = None,
) -> None:
    """Write a governance audit log entry."""
    db.add(
        GovernanceAuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8]}",
            event_type=event_type,
            actor_type=actor_type,
            actor_id=actor_id,
            spiffe_id=spiffe_id,
            target_type=target_type,
            target_id=target_id,
            decision=decision,
            reason=reason[:512] if reason else "",
            details=details[:2048] if details else "",
            trace_id=trace_id,
            ip_address=ip_address,
        )
    )
