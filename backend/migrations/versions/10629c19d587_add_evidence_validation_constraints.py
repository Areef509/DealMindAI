
"""add evidence validation constraints

Revision ID: 10629c19d587
Revises: 4f8a2c91d7e3
Create Date: 2026-12-20
"""

from alembic import op


revision = "10629c19d587"
down_revision = "4f8a2c91d7e3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_evidence_valid_source_range",
        "interaction_evidence",
        """
        (
            source_start IS NULL
            AND source_end IS NULL
        )
        OR
        (
            source_start IS NOT NULL
            AND source_end IS NOT NULL
            AND source_start >= 0
            AND source_end > source_start
        )
        """,
    )

    op.create_check_constraint(
        "ck_evidence_valid_confidence",
        "interaction_evidence",
        "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_evidence_valid_confidence",
        "interaction_evidence",
        type_="check",
    )

    op.drop_constraint(
        "ck_evidence_valid_source_range",
        "interaction_evidence",
        type_="check",
    )
