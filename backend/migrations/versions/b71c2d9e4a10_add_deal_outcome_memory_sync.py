"""add deal outcome memory sync

Revision ID: b71c2d9e4a10
Revises: e9989073e3f6
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b71c2d9e4a10"
down_revision: Union[str, Sequence[str], None] = "e9989073e3f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Required for a tenant-scoped composite foreign key.
    op.create_unique_constraint(
        "uq_deal_outcome_tenant_id",
        "deal_outcomes",
        ["tenant_id", "id"],
    )

    op.create_table(
        "deal_outcome_memory_syncs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("outcome_id", sa.Uuid(), nullable=False),
        sa.Column("bank_id", sa.String(length=120), nullable=False),
        sa.Column("operation_id", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("submitted_memory_count", sa.Integer(), nullable=False),
        sa.Column("retained_memory_count", sa.Integer(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),

        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed', 'cancelled')",
            name="ck_outcome_memory_sync_valid_status",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_outcome_memory_sync_nonnegative_attempts",
        ),
        sa.CheckConstraint(
            "submitted_memory_count >= 0",
            name="ck_outcome_memory_sync_nonnegative_submitted",
        ),
        sa.CheckConstraint(
            "retained_memory_count IS NULL OR retained_memory_count >= 0",
            name="ck_outcome_memory_sync_nonnegative_retained",
        ),

        sa.ForeignKeyConstraint(
            ["tenant_id", "outcome_id"],
            ["deal_outcomes.tenant_id", "deal_outcomes.id"],
            name="fk_outcome_memory_sync_tenant_outcome",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            ondelete="CASCADE",
        ),

        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "outcome_id",
            name="uq_outcome_memory_sync_tenant_outcome",
        ),
        sa.UniqueConstraint(
            "operation_id",
            name="uq_outcome_memory_sync_operation",
        ),
    )

    op.create_index(
        "ix_outcome_memory_sync_tenant_status",
        "deal_outcome_memory_syncs",
        ["tenant_id", "status"],
        unique=False,
    )

    # Force tenant isolation, including for table owners.
    op.execute(
        "ALTER TABLE deal_outcome_memory_syncs ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        "ALTER TABLE deal_outcome_memory_syncs FORCE ROW LEVEL SECURITY"
    )

    op.execute(
        """
        CREATE POLICY outcome_memory_sync_tenant_isolation
        ON deal_outcome_memory_syncs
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
        )
        """
    )

    op.execute(
        "REVOKE ALL ON TABLE deal_outcome_memory_syncs FROM PUBLIC"
    )
    op.execute(
        "REVOKE ALL ON TABLE deal_outcome_memory_syncs FROM dealmind_runtime"
    )
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE
        ON TABLE deal_outcome_memory_syncs
        TO dealmind_runtime
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS outcome_memory_sync_tenant_isolation
        ON deal_outcome_memory_syncs
        """
    )

    op.drop_index(
        "ix_outcome_memory_sync_tenant_status",
        table_name="deal_outcome_memory_syncs",
    )

    op.drop_table("deal_outcome_memory_syncs")

    op.drop_constraint(
        "uq_deal_outcome_tenant_id",
        "deal_outcomes",
        type_="unique",
    )