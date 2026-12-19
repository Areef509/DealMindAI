
"""add opportunity learning origin

Revision ID: ec511c5cd582
Revises: b71c2d9e4a10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ec511c5cd582"
down_revision: Union[str, Sequence[str], None] = "b71c2d9e4a10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing and newly created opportunities default to real.
    op.add_column(
        "opportunities",
        sa.Column(
            "learning_origin",
            sa.String(length=10),
            nullable=False,
            server_default=sa.text("'real'"),
        ),
    )

    # Enforce valid classifications at the database level.
    op.create_check_constraint(
        "ck_opportunities_learning_origin",
        "opportunities",
        "learning_origin IN ('real', 'synthetic')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_opportunities_learning_origin",
        "opportunities",
        type_="check",
    )

    op.drop_column("opportunities", "learning_origin")
