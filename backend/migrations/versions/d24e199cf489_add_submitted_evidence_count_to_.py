
"""add submitted evidence count to hindsight sync

Revision ID: d24e199cf489
Revises: 793adbc320c3
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d24e199cf489"
down_revision: Union[str, Sequence[str], None] = "793adbc320c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add submitted evidence count and enforce non-negative values."""

    op.add_column(
        "hindsight_memory_syncs",
        sa.Column(
            "submitted_evidence_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )

    # Match the ORM model: application-side default, no DB server default.
    op.alter_column(
        "hindsight_memory_syncs",
        "submitted_evidence_count",
        server_default=None,
    )

    op.create_check_constraint(
        "ck_hindsight_sync_nonnegative_submitted_count",
        "hindsight_memory_syncs",
        "submitted_evidence_count >= 0",
    )


def downgrade() -> None:
    """Remove submitted evidence count."""

    op.drop_constraint(
        "ck_hindsight_sync_nonnegative_submitted_count",
        "hindsight_memory_syncs",
        type_="check",
    )

    op.drop_column(
        "hindsight_memory_syncs",
        "submitted_evidence_count",
    )
