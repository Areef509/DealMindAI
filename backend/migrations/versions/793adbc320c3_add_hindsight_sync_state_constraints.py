
"""add hindsight sync state constraints

Revision ID: 793adbc320c3
Revises: 6826519203bf
Create Date: 2026-12-17 17:27:59.516551
"""

from typing import Sequence, Union

from alembic import op


revision: str = "793adbc320c3"
down_revision: Union[str, Sequence[str], None] = "6826519203bf"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Enforce valid Hindsight synchronization states and counters."""

    op.create_check_constraint(
        "ck_hindsight_sync_valid_status",
        "hindsight_memory_syncs",
        "status IN ('pending', 'processing', 'completed', 'failed', 'cancelled')",
    )

    op.create_check_constraint(
        "ck_hindsight_sync_nonnegative_attempts",
        "hindsight_memory_syncs",
        "attempt_count >= 0",
    )

    op.create_check_constraint(
        "ck_hindsight_sync_nonnegative_evidence_count",
        "hindsight_memory_syncs",
        "retained_evidence_count >= 0",
    )


def downgrade() -> None:
    """Remove Hindsight synchronization constraints."""

    op.drop_constraint(
        "ck_hindsight_sync_nonnegative_evidence_count",
        "hindsight_memory_syncs",
        type_="check",
    )

    op.drop_constraint(
        "ck_hindsight_sync_nonnegative_attempts",
        "hindsight_memory_syncs",
        type_="check",
    )

    op.drop_constraint(
        "ck_hindsight_sync_valid_status",
        "hindsight_memory_syncs",
        type_="check",
    )
