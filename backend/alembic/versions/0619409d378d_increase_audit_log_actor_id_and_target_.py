"""increase governance_audit_logs actor_id and target_id to VARCHAR(36) for UUID

Revision ID: 0619409d378d
Revises: add_user_tenant_onboarding
Create Date: 2026-05-19 16:27:29.680277
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0619409d378d'
down_revision: Union[str, None] = 'add_user_tenant_onboarding'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        'governance_audit_logs', 'actor_id',
        existing_type=sa.String(length=32),
        type_=sa.String(length=36),
        existing_nullable=True,
    )
    op.alter_column(
        'governance_audit_logs', 'target_id',
        existing_type=sa.String(length=32),
        type_=sa.String(length=36),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        'governance_audit_logs', 'actor_id',
        existing_type=sa.String(length=36),
        type_=sa.String(length=32),
        existing_nullable=True,
    )
    op.alter_column(
        'governance_audit_logs', 'target_id',
        existing_type=sa.String(length=36),
        type_=sa.String(length=32),
        existing_nullable=True,
    )
