"""What each household plans to eat, nothing at first (epic meal-plan, T1).

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "planned_meals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("label", sa.String(length=10), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("from_recipe", sa.Boolean(), nullable=False),
        sa.Column("recipe_id", sa.Uuid(), nullable=True),
        sa.Column("servings", sa.Integer(), nullable=True),
        sa.Column("leftovers", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "CASE WHEN from_recipe THEN leftovers = (servings IS NULL)"
            " ELSE recipe_id IS NULL AND servings IS NULL AND NOT leftovers END",
            name="ck_planned_meals_kind",
        ),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_planned_meals_household_id_day", "planned_meals", ["household_id", "day"])
    op.create_index("ix_planned_meals_recipe_id", "planned_meals", ["recipe_id"])


def downgrade() -> None:
    op.drop_table("planned_meals")
