"""Synchronize AgentCapability from AgentTool.enabled entries.

When an Agent's tools are enabled or disabled in ToolsManager,
this service keeps AgentCapability (REBAC Layer 2) in sync automatically.

Data flow:
    ToolsManager enables tool
        → AgentTool.enabled = True
        → sync_capabilities_from_tools() creates AgentCapability
        → REBAC Layer 2 now grants the tool to the agent

    ToolsManager disables tool
        → AgentTool.enabled = False
        → sync_capabilities_from_tools() removes AgentCapability
        → REBAC Layer 2 no longer grants the tool
"""

import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tool import Tool, AgentTool
from app.models.governance import AgentCapability, _gen_id


async def sync_capabilities_from_tools(
    db: AsyncSession, agent_id: str | uuid.UUID
) -> dict:
    """Sync AgentCapability from enabled AgentTool entries.

    Called whenever AgentTool.enabled changes so that AgentCapability
    (REBAC Layer 2) stays in sync automatically.

    Args:
        db: Database session.
        agent_id: The agent whose tools should be synchronized.

    Returns:
        dict with keys: agent_id, added (list of tool names), removed (list of tool names)
    """
    agent_id_str = str(agent_id)

    # Get only enabled tools for this agent
    tool_result = await db.execute(
        select(Tool.name, Tool.display_name)
        .join(AgentTool, AgentTool.tool_id == Tool.id)
        .where(
            AgentTool.agent_id == uuid.UUID(agent_id_str),
            AgentTool.enabled == True,
        )
    )
    tools = tool_result.all()
    enabled_tools = {name for name, _ in tools}
    enabled_display = {name: display for name, display in tools}

    cap_result = await db.execute(
        select(AgentCapability).where(AgentCapability.agent_id == agent_id_str)
    )
    existing_caps = {c.tool_name: c for c in cap_result.scalars().all()}

    added = []
    removed = []

    # Add: tool is enabled but has no AgentCapability yet
    for tool_name in enabled_tools:
        if tool_name not in existing_caps:
            cap = AgentCapability(
                id=_gen_id("CAP"),
                agent_id=agent_id_str,
                tool_name=tool_name,
                description=enabled_display.get(tool_name, ""),
            )
            db.add(cap)
            added.append(tool_name)

    # Remove: has AgentCapability but tool is no longer enabled
    for tool_name, cap in existing_caps.items():
        if tool_name not in enabled_tools:
            await db.delete(cap)
            removed.append(tool_name)

    if added or removed:
        await db.flush()

    return {"agent_id": agent_id_str, "added": added, "removed": removed}
