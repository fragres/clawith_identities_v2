"""increase UUID fields to VARCHAR(36) in governance tables

UUID strings (e.g. "a1b2c3d4-e5f6-7890-abcd-ef1234567890") are 36 chars,
but governance model fields were defined as String(32), causing INSERT to fail
with: value too long for type character varying(32)

Revision ID: 7f2a1b3c4d5e
Revises: 0619409d378d
Create Date: 2026-05-19 18:15:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7f2a1b3c4d5e"
down_revision: Union[str, None] = "0619409d378d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # agent_capabilities: agent_id stores UUID
    op.alter_column(
        "agent_capabilities", "agent_id",
        existing_type=sa.String(length=32),
        type_=sa.String(length=36),
        existing_nullable=False,
    )
    # agent_identities: agent_id stores UUID (the primary trigger of the bug)
    op.alter_column(
        "agent_identities", "agent_id",
        existing_type=sa.String(length=32),
        type_=sa.String(length=36),
        existing_nullable=False,
    )
    # rebac_policies: tenant_id stores UUID
    op.alter_column(
        "rebac_policies", "tenant_id",
        existing_type=sa.String(length=32),
        type_=sa.String(length=36),
        existing_nullable=True,
    )
    # identity_federations: internal_user_id stores UUID
    op.alter_column(
        "identity_federations", "internal_user_id",
        existing_type=sa.String(length=32),
        type_=sa.String(length=36),
        existing_nullable=False,
    )
    # identity_federations: internal_agent_id stores UUID
    op.alter_column(
        "identity_federations", "internal_agent_id",
        existing_type=sa.String(length=32),
        type_=sa.String(length=36),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "agent_capabilities", "agent_id",
        existing_type=sa.String(length=36),
        type_=sa.String(length=32),
        existing_nullable=False,
    )
    op.alter_column(
        "agent_identities", "agent_id",
        existing_type=sa.String(length=36),
        type_=sa.String(length=32),
        existing_nullable=False,
    )
    op.alter_column(
        "rebac_policies", "tenant_id",
        existing_type=sa.String(length=36),
        type_=sa.String(length=32),
        existing_nullable=True,
    )
    op.alter_column(
        "identity_federations", "internal_user_id",
        existing_type=sa.String(length=36),
        type_=sa.String(length=32),
        existing_nullable=False,
    )
    op.alter_column(
        "identity_federations", "internal_agent_id",
        existing_type=sa.String(length=36),
        type_=sa.String(length=32),
        existing_nullable=True,
    )
