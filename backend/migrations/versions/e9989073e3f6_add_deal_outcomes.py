
"""add deal outcomes

Revision ID: e9989073e3f6
Revises: d24e199cf489
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e9989073e3f6"
down_revision: Union[str, Sequence[str], None] = "d24e199cf489"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "deal_outcomes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("opportunity_id", sa.Uuid(), nullable=False),
        sa.Column("source_interaction_id", sa.Uuid(), nullable=False),
        sa.Column("recorded_by", sa.Uuid(), nullable=False),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("outcome_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),

        sa.CheckConstraint(
            "origin IN ('real', 'synthetic')",
            name="ck_deal_outcome_valid_origin",
        ),
        sa.CheckConstraint(
            "outcome IN ('won', 'lost', 'stalled')",
            name="ck_deal_outcome_valid_outcome",
        ),

        sa.ForeignKeyConstraint(
            ["tenant_id", "opportunity_id"],
            ["opportunities.tenant_id", "opportunities.id"],
            name="fk_deal_outcome_tenant_opportunity",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "recorded_by"],
            ["tenant_memberships.tenant_id", "tenant_memberships.user_id"],
            name="fk_deal_outcome_tenant_recorder",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "source_interaction_id"],
            ["interactions.tenant_id", "interactions.id"],
            name="fk_deal_outcome_tenant_interaction",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "opportunity_id",
            name="uq_deal_outcome_tenant_opportunity",
        ),
    )

    op.create_index(
        "ix_deal_outcomes_tenant_origin_outcome",
        "deal_outcomes",
        ["tenant_id", "origin", "outcome"],
        unique=False,
    )

    # Enable and force tenant isolation.
    op.execute(
        "ALTER TABLE deal_outcomes ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        "ALTER TABLE deal_outcomes FORCE ROW LEVEL SECURITY"
    )

    # Runtime users can access only their active tenant's records.
    op.execute(
        """
        CREATE POLICY deal_outcome_tenant_isolation
        ON deal_outcomes
        FOR ALL
        TO dealmind_runtime
        USING (
            tenant_id = current_setting('app.current_tenant_id')::uuid
        )
        WITH CHECK (
            tenant_id = current_setting('app.current_tenant_id')::uuid
        )
        """
    )

    # Explicitly restrict runtime permissions.
    op.execute(
        "REVOKE ALL ON TABLE deal_outcomes FROM PUBLIC"
    )
    op.execute(
        "REVOKE ALL ON TABLE deal_outcomes FROM dealmind_runtime"
    )
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE
        ON TABLE deal_outcomes
        TO dealmind_runtime
        """
    )


def downgrade() -> None:
    # Remove the table and its security policy by dropping the table.
    op.drop_index(
        "ix_deal_outcomes_tenant_origin_outcome",
        table_name="deal_outcomes",
    )
    op.drop_table("deal_outcomes")
