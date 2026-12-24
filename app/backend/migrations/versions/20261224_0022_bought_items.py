"""What a household bought is kept, also when the item is gone from the groceries.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "bought_items",
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("bought_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amounts", postgresql.JSONB(), nullable=False),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("household_id", "name", "bought_at"),
    )
    # What was ticked off and isn't deleted yet.
    op.execute(
        "INSERT INTO bought_items (household_id, name, bought_at, amounts)"
        " SELECT household_id, name, bought_at, bought FROM groceries"
        " WHERE bought_at IS NOT NULL ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.drop_table("bought_items")
