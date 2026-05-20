"""Add governance tables — REBAC, SPIFFE, Federation, and Audit.

Creates the following tables:
  - agent_capabilities     (REBAC Factor 1: Agent → Tool)
  - agent_identities       (REBAC Factor 2/5: Agent SPIFFE Identity)
  - governance_audit_logs  (REBAC audit trail)
  - rebac_policies         (REBAC Factor 3: Policy allow/deny)
  - identity_federations   (REBAC Layer 1: Cross-platform identity map)
  - trust_domains          (SPIFFE Trust Domain configuration)

Revision ID: add_governance_tables
Revises: 7f2a1b3c4d5e
Create Date: 2026-05-20
"""

from alembic import op
import sqlalchemy as sa

revision: str = "add_governance_tables"
down_revision: str = "7f2a1b3c4d5e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── agent_capabilities ───────────────────────────────────────────────────
    op.create_table(
        "agent_capabilities",
        sa.Column("id", sa.String(32), primary_key=True, nullable=False),
        sa.Column("agent_id", sa.String(36), nullable=False, index=True),
        sa.Column("tool_name", sa.String(128), nullable=False),
        sa.Column("description", sa.String(256), server_default=""),
        sa.Column(
            "registered_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    # ── agent_identities ─────────────────────────────────────────────────────
    op.create_table(
        "agent_identities",
        sa.Column("id", sa.String(32), primary_key=True, nullable=False),
        sa.Column("agent_id", sa.String(36), nullable=False, unique=True, index=True),
        sa.Column("spiffe_id", sa.String(256), nullable=False, unique=True),
        sa.Column("svid_cert_pem", sa.Text, nullable=True),
        sa.Column("svid_key_pem", sa.Text, nullable=True),
        sa.Column("client_secret_hash", sa.String(256), nullable=True),
        sa.Column("platform", sa.String(32), server_default="native"),
        sa.Column("status", sa.String(32), server_default="pending"),
        sa.Column(
            "registered_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
    )

    # ── governance_audit_logs ────────────────────────────────────────────────
    op.create_table(
        "governance_audit_logs",
        sa.Column("id", sa.String(32), primary_key=True, nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False, index=True),
        sa.Column("actor_type", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(36), nullable=True),
        sa.Column("spiffe_id", sa.String(256), nullable=True),
        sa.Column("target_type", sa.String(32), nullable=True),
        sa.Column("target_id", sa.String(36), nullable=True),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(512), nullable=True),
        sa.Column("details", sa.String(2048), nullable=True),
        sa.Column("trace_id", sa.String(32), nullable=True, index=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    # ── rebac_policies ───────────────────────────────────────────────────────
    op.create_table(
        "rebac_policies",
        sa.Column("id", sa.String(32), primary_key=True, nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("description", sa.String(512), server_default=""),
        sa.Column("priority", sa.Integer, server_default="0"),
        sa.Column("allowed_tools", sa.String(1024), server_default=""),
        sa.Column("denied_tools", sa.String(1024), server_default=""),
        sa.Column("tenant_id", sa.String(36), nullable=True, index=True),
        sa.Column("is_global", sa.Boolean, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
    )

    # ── identity_federations ─────────────────────────────────────────────────
    op.create_table(
        "identity_federations",
        sa.Column("id", sa.String(32), primary_key=True, nullable=False),
        sa.Column("internal_user_id", sa.String(36), nullable=False, index=True),
        sa.Column("internal_agent_id", sa.String(36), nullable=True),
        sa.Column("external_platform", sa.String(64), nullable=False, index=True),
        sa.Column("external_user_id", sa.String(256), nullable=False),
        sa.Column("external_email", sa.String(256), nullable=True),
        sa.Column("oidc_issuer", sa.String(256), nullable=True),
        sa.Column(
            "mapped_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("mapped_by", sa.String(32), server_default="admin"),
    )

    # ── trust_domains ───────────────────────────────────────────────────────
    op.create_table(
        "trust_domains",
        sa.Column("id", sa.String(64), primary_key=True, nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("endpoint", sa.String(256), nullable=True),
        sa.Column("trust_bundle_pem", sa.Text, nullable=True),
        sa.Column("is_ours", sa.Boolean, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    # ── seed default trust domain ────────────────────────────────────────────
    op.execute(
        "INSERT INTO trust_domains (id, name, endpoint, is_ours, created_at) "
        "VALUES ('assa-pro', 'ASSA Pro Trust Domain', '/api/spiffe/bundle', true, NOW()) "
        "ON CONFLICT (id) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_table("trust_domains")
    op.drop_table("identity_federations")
    op.drop_table("rebac_policies")
    op.drop_table("governance_audit_logs")
    op.drop_table("agent_identities")
    op.drop_table("agent_capabilities")
