
"""add hindsight memory sync tracking

Revision ID: 6826519203bf
Revises: cdaba0d8df0d
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "6826519203bf"
down_revision: Union[str, Sequence[str], None] = "cdaba0d8df0d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "hindsight_memory_syncs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("opportunity_id", sa.Uuid(), nullable=False),
        sa.Column("interaction_id", sa.Uuid(), nullable=False),
        sa.Column("bank_id", sa.String(120), nullable=False),
        sa.Column("operation_id", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("retained_evidence_count", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "interaction_id"],
            ["interactions.tenant_id", "interactions.id"],
            name="fk_hindsight_sync_tenant_interaction",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "opportunity_id"],
            ["opportunities.tenant_id", "opportunities.id"],
            name="fk_hindsight_sync_tenant_opportunity",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "operation_id",
            name="uq_hindsight_sync_operation",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "interaction_id",
            name="uq_hindsight_sync_tenant_interaction",
        ),
    )

    op.create_index(
        "ix_hindsight_sync_tenant_status",
        "hindsight_memory_syncs",
        ["tenant_id", "status"],
    )

    # Enforce tenant isolation for the restricted application role.
    op.execute("""
        ALTER TABLE hindsight_memory_syncs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE hindsight_memory_syncs FORCE ROW LEVEL SECURITY;

        CREATE POLICY hindsight_sync_tenant_isolation
        ON hindsight_memory_syncs
        FOR ALL
        TO dealmind_runtime
        USING (
            tenant_id =
            NULLIF(
                current_setting('app.current_tenant_id', true),
                ''
            )::uuid
        )
        WITH CHECK (
            tenant_id =
            NULLIF(
                current_setting('app.current_tenant_id', true),
                ''
            )::uuid
        );

        GRANT SELECT, INSERT, UPDATE
        ON hindsight_memory_syncs
        TO dealmind_runtime;

        REVOKE DELETE
        ON hindsight_memory_syncs
        FROM dealmind_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP POLICY IF EXISTS
        hindsight_sync_tenant_isolation
        ON hindsight_memory_syncs;
    """)

    op.drop_index(
        "ix_hindsight_sync_tenant_status",
        table_name="hindsight_memory_syncs",
    )
    op.drop_table("hindsight_memory_syncs")
