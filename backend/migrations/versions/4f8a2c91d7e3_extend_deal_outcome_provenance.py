
"""extend deal outcomes for historical provenance

Revision ID: 4f8a2c91d7e3
Revises: ec511c5cd582
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4f8a2c91d7e3"
down_revision: Union[str, Sequence[str], None] = "ec511c5cd582"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Historical CRM imports may not have a source interaction.
    op.alter_column(
        "deal_outcomes",
        "source_interaction_id",
        existing_type=sa.UUID(),
        nullable=True,
    )

    # Historical CRM datasets frequently do not contain explanations.
    op.alter_column(
        "deal_outcomes",
        "reason",
        existing_type=sa.Text(),
        nullable=True,
    )

    # Existing records are manual records with user-reported rationales.
    op.add_column(
        "deal_outcomes",
        sa.Column(
            "rationale_verification",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'user_reported_unverified'"),
        ),
    )

    op.add_column(
        "deal_outcomes",
        sa.Column(
            "source_type",
            sa.String(length=30),
            nullable=False,
            server_default=sa.text("'manual'"),
        ),
    )

    op.add_column(
        "deal_outcomes",
        sa.Column(
            "source_dataset",
            sa.String(length=120),
            nullable=True,
        ),
    )

    op.add_column(
        "deal_outcomes",
        sa.Column(
            "source_record_id",
            sa.String(length=200),
            nullable=True,
        ),
    )

    # Validate source provenance.
    op.create_check_constraint(
        "ck_deal_outcome_valid_source_type",
        "deal_outcomes",
        "source_type IN ('manual', 'historical_import')",
    )

    op.create_check_constraint(
        "ck_deal_outcome_source_provenance",
        "deal_outcomes",
        """
        (
            source_type = 'manual'
            AND source_dataset IS NULL
            AND source_record_id IS NULL
        )
        OR
        (
            source_type = 'historical_import'
            AND source_dataset IS NOT NULL
            AND source_record_id IS NOT NULL
        )
        """,
    )

    op.create_check_constraint(
        "ck_deal_outcome_rationale_verification",
        "deal_outcomes",
        """
        (
            reason IS NULL
            AND rationale_verification = 'not_provided'
        )
        OR
        (
            reason IS NOT NULL
            AND rationale_verification = 'user_reported_unverified'
        )
        """,
    )

    # Prevent duplicate imports of the same source record within a tenant.
    # PostgreSQL permits multiple NULL values, so ordinary manual outcomes
    # do not conflict with this constraint.
    op.create_unique_constraint(
        "uq_deal_outcome_source_record",
        "deal_outcomes",
        [
            "tenant_id",
            "source_type",
            "source_dataset",
            "source_record_id",
        ],
    )


def downgrade() -> None:
    # Do not silently discard historical provenance or restore NOT NULL
    # while imported outcomes without interactions or rationales exist.
    connection = op.get_bind()

    incompatible_count = connection.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM deal_outcomes
            WHERE source_interaction_id IS NULL
               OR reason IS NULL
               OR source_type <> 'manual'
            """
        )
    ).scalar_one()

    if incompatible_count:
        raise RuntimeError(
            "Cannot downgrade deal outcome provenance migration: "
            "historical outcomes contain information or nullable fields "
            "that the previous schema cannot represent."
        )

    op.drop_constraint(
        "uq_deal_outcome_source_record",
        "deal_outcomes",
        type_="unique",
    )

    op.drop_constraint(
        "ck_deal_outcome_rationale_verification",
        "deal_outcomes",
        type_="check",
    )

    op.drop_constraint(
        "ck_deal_outcome_source_provenance",
        "deal_outcomes",
        type_="check",
    )

    op.drop_constraint(
        "ck_deal_outcome_valid_source_type",
        "deal_outcomes",
        type_="check",
    )

    op.drop_column("deal_outcomes", "source_record_id")
    op.drop_column("deal_outcomes", "source_dataset")
    op.drop_column("deal_outcomes", "source_type")
    op.drop_column("deal_outcomes", "rationale_verification")

    op.alter_column(
        "deal_outcomes",
        "reason",
        existing_type=sa.Text(),
        nullable=False,
    )

    op.alter_column(
        "deal_outcomes",
        "source_interaction_id",
        existing_type=sa.UUID(),
        nullable=False,
    )
