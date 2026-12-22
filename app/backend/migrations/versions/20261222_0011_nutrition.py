"""Nutrition on recipes, the log and the targets (epic nutrition, T1).

Recipes from before have no nutrition.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NUTRIENTS = ("calories", "protein", "carbs", "fat")


def _nutrition() -> list[sa.Column]:
    return [sa.Column(name, sa.Numeric(8, 1), nullable=True) for name in NUTRIENTS]


def upgrade() -> None:
    for column in _nutrition():
        op.add_column("recipes", column)
    op.add_column(
        "recipes",
        sa.Column("nutrition_outdated", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_check_constraint(
        "ck_recipes_nutrition", "recipes", "num_nonnulls(calories, protein, carbs, fat) IN (0, 4)"
    )
    op.create_table(
        "log_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("servings", sa.Numeric(6, 3), nullable=True),
        sa.Column("recipe_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        *_nutrition(),
        sa.CheckConstraint(
            "num_nonnulls(calories, protein, carbs, fat) > 0", name="ck_log_entries_nutrition"
        ),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_log_entries_recipe_id"), "log_entries", ["recipe_id"], unique=False)
    op.create_index("ix_log_entries_user_id_day", "log_entries", ["user_id", "day"], unique=False)
    op.create_table(
        "nutrition_targets",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        *_nutrition(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("nutrition_targets")
    op.drop_table("log_entries")
    op.drop_constraint("ck_recipes_nutrition", "recipes", type_="check")
    op.drop_column("recipes", "nutrition_outdated")
    for name in reversed(NUTRIENTS):
        op.drop_column("recipes", name)
