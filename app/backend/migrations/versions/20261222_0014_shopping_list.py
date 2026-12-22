"""Each household's shopping list, with what its pantry has as low or out (epic shopping-list, T1).

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shopping_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("by_hand", sa.Boolean(), nullable=False),
        sa.Column("restock", sa.Boolean(), nullable=False),
        sa.Column("own", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("ticked", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("household_id", "name"),
    )
    op.create_table(
        "removed_shopping_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("item", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("from_meals", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_removed_shopping_items_household_id", "removed_shopping_items", ["household_id"]
    )
    op.create_table(
        "shopping_meals",
        sa.Column("meal_id", sa.Uuid(), nullable=False),
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("meal_id"),
    )
    op.create_index("ix_shopping_meals_household_id_day", "shopping_meals", ["household_id", "day"])
    op.create_table(
        "shopping_meal_needs",
        sa.Column("meal_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("optional", sa.Boolean(), nullable=False),
        sa.Column("needed", sa.Double(), nullable=False),
        sa.Column("got", sa.Double(), nullable=False),
        sa.Column("left_out", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["meal_id"], ["shopping_meals.meal_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("meal_id", "name", "unit", "optional"),
    )
    op.create_table(
        "shopping_choices",
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("section", sa.String(length=30), nullable=True),
        sa.Column("place", sa.String(length=10), nullable=True),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("household_id", "name"),
    )
    op.execute(
        "INSERT INTO shopping_items"
        " (id, household_id, name, by_hand, restock, own, note, ticked, version)"
        " SELECT gen_random_uuid(), household_id, name, false, true, '{}', '', false, 1"
        " FROM pantry_items WHERE state IN ('low', 'out')"
    )


def downgrade() -> None:
    op.drop_table("shopping_choices")
    op.drop_table("shopping_meal_needs")
    op.drop_table("shopping_meals")
    op.drop_table("removed_shopping_items")
    op.drop_table("shopping_items")
