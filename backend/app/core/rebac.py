"""REBAC Three-Layer Decision Engine.

Three-layer model (User → Agent → Tool → Policy):
  Layer 1 (REBAC 1/5):  user → has_access → agent       (AgentPermission table)
  Layer 2 (REBAC 2/5):  agent → has_enabled_tool → tool (AgentTool table)
  Layer 3 (REBAC 3/5):  policy → allow/deny → tool      (REBACPolicy table)
  Guard 1 (REBAC 4/5):  user → owns → agent              (Agent.creator_id, management-only)
  Guard 2 (REBAC 5/5):  agent → status → active           (AgentIdentity)

Ownership (Guard 1) is operation-specific:
  - Tool execution: not checked  (ownership does not grant tool access)
  - Management operations (delete agent, update config): mandatory ownership check

Note: AgentCapability table is maintained by capability_sync.py as a read cache of
enabled AgentTool entries. The REBAC engine queries AgentTool directly for truth.
"""

import uuid
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent, AgentPermission
from app.models.user import User
from app.models.governance import (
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
        """REBAC 1/5: Does the agent have this tool enabled?

        Checks AgentTool: is there an enabled assignment of this tool to this agent?
        This is the single source of truth — no need for a separate AgentCapability table.
        """
        from app.models.tool import Tool, AgentTool

        # Join AgentTool → Tool to find the tool by name, then check if it's enabled
        result = await self.db.execute(
            select(AgentTool).where(
                AgentTool.agent_id == uuid.UUID(agent_id),
                AgentTool.enabled == True,
            )
        )
        at_records = result.scalars().all()
        if not at_records:
            return False

        # Check if any of the enabled assignments match the requested tool name
        tool_ids = [at.tool_id for at in at_records]
        tool_result = await self.db.execute(
            select(Tool.name).where(Tool.id.in_(tool_ids), Tool.name == tool)
        )
        return tool_result.scalar_one_or_none() is not None

    # ─── 2nd Factor: User permission ──────────────────────────────────────

    async def check_user_permission(self, user_id: str, agent_id: str, tool: str) -> bool:
        """REBAC 2/5: Does the user have access to this agent?

        Checks AgentPermission table: does this user have use/manage/edit access to this agent?
        The actual tool check is done by Layer 1 (AgentCapability).
        Returns True if user has any permission level on the agent.
        """
        perm_result = await self.db.execute(
            select(AgentPermission).where(
                AgentPermission.agent_id == uuid.UUID(agent_id),
                AgentPermission.scope_type == "user",
                AgentPermission.scope_id == uuid.UUID(user_id),
            )
        )
        perm = perm_result.scalar_one_or_none()
        if perm and perm.access_level in ("use", "manage", "edit"):
            return True

        fallback_agent_result = await self.db.execute(
            select(Agent).where(Agent.id == uuid.UUID(agent_id))
        )
        agent = fallback_agent_result.scalar_one_or_none()
        if agent and getattr(agent, "creator_id", None) and str(agent.creator_id) == user_id:
            return True

        return False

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
        """REBAC 4/5: Is the user the owner of this agent?

        Strictly checks Agent.creator_id — AgentPermission is NOT ownership.
        Ownership is required only for management operations (delete, update config).
        """
        result = await self.db.execute(select(Agent).where(Agent.id == uuid.UUID(agent_id)))
        agent = result.scalar_one_or_none()
        if not agent:
            return False
        return getattr(agent, "creator_id", None) is not None and str(agent.creator_id) == user_id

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
        operation_type: str = "tool",
    ) -> dict:
        """Run all five REBAC checks and return the decision.

        Three-layer model:
          Layer 1: User → Agent access        (AgentPermission)
          Layer 2: Agent → enabled tool      (AgentTool)
          Layer 3: Global policy              (REBACPolicy)
          Guard 1: Ownership                  (Agent.creator_id, management-only)
          Guard 2: Agent active               (AgentIdentity)

        Args:
            operation_type: "tool" (default) — tool execution, ownership not required
                           "manage"          — agent management, ownership required
        """
        perm = await self.check_user_permission(user_id, agent_id, tool)
        cap = await self.check_capability(agent_id, tool)
        policy_ok, policy_reason = await self.check_policy(tool, tenant_id)
        owns = await self.check_ownership(user_id, agent_id)
        active = await self.check_agent_active(agent_id)

        # Guard 1 (ownership) is required only for management operations.
        # Tool execution does not require ownership — AgentPermission is sufficient.
        if operation_type == "manage":
            owns_guard = owns
        else:
            owns_guard = True  # tool calls skip ownership check

        allowed = cap and perm and policy_ok and owns_guard and active

        if operation_type == "manage":
            owns_check = f"[Guard 1] 所有权: {'✅' if owns else '❌'} user={user_id} owns agent={agent_id}"
        else:
            owns_check = f"[Guard 1] 所有权: ⏭️ 跳过 (工具调用不校验所有权)"

        checks = [
            f"[Layer 1] 用户-Agent授权: {'✅' if perm else '❌'} user={user_id} → agent={agent_id}",
            f"[Layer 2] Agent工具能力: {'✅' if cap else '❌'} agent={agent_id} has {tool}",
            f"[Layer 3] 全局策略: {'✅' if policy_ok else '❌'} {policy_reason}",
            owns_check,
            f"[Guard 2] Agent状态: {'✅' if active else '❌'} agent={agent_id} active",
        ]

        return {
            "allowed": allowed,
            "checks": checks,
            "decision_reason": " | ".join(checks),
            "model": "REBAC Three-Layer engine",
            "operation_type": operation_type,
            "requested_tool": tool,
            "agent_id": agent_id,
            "user_id": user_id,
        }

    # ─── Scope computation ────────────────────────────────────────────────

    async def compute_scopes(
        self, agent_id: str, user_id: str, tenant_id: str | None = None
    ) -> list[str]:
        """Compute final authorized scopes for tool execution.

        Applies the three-layer model for tool execution (ownership not checked):
          Layer 1 (AgentPermission): user must have access to the agent
          Layer 2 (AgentTool): agent must have the tool enabled
          Layer 3 (REBACPolicy): policy must allow the tool
        """
        from app.models.tool import Tool, AgentTool

        if not await self.check_user_permission(user_id, agent_id, ""):
            return []

        # Layer 2: get all enabled tools for this agent via AgentTool → Tool join
        cap_result = await self.db.execute(
            select(Tool.name)
            .join(AgentTool, AgentTool.tool_id == Tool.id)
            .where(
                AgentTool.agent_id == uuid.UUID(agent_id),
                AgentTool.enabled == True,
            )
        )
        agent_tools = {r[0] for r in cap_result.fetchall()}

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

        if not policy_allows:
            return sorted(agent_tools - policy_denies)

        final = (agent_tools & policy_allows) - policy_denies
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
