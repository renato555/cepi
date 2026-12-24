"""Groceries without what is at home, and what is left out of recipes (epic restock).

What was at home is deleted, unless it was only just bought; the downgrade doesn't bring it back.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "left_out_items",
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("household_id", "name"),
    )
    op.execute("DELETE FROM groceries WHERE NOT to_buy AND bought IS NULL")
    op.drop_constraint("ck_groceries_amounts", "groceries")
    op.create_check_constraint(
        "ck_groceries_amounts",
        "groceries",
        "CASE WHEN to_buy THEN bought IS NULL ELSE bought IS NOT NULL AND amounts = '{}' END",
    )
    op.drop_column("groceries", "changed_at")


def downgrade() -> None:
    op.add_column(
        "groceries",
        sa.Column(
            "changed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.alter_column("groceries", "changed_at", server_default=None)
    op.drop_constraint("ck_groceries_amounts", "groceries")
    op.create_check_constraint(
        "ck_groceries_amounts",
        "groceries",
        "CASE WHEN to_buy THEN bought IS NULL ELSE amounts = '{}' END",
    )
    op.drop_table("left_out_items")
