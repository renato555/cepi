"""No meal plan, food log or targets any more, and what was in them is gone (epic restock).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NUTRIENTS = ("calories", "protein", "carbs", "fat")


def _nutrition() -> list[sa.Column]:
    return [sa.Column(name, sa.Numeric(8, 1), nullable=True) for name in NUTRIENTS]


def upgrade() -> None:
    op.drop_table("planned_meals")
    op.drop_table("nutrition_targets")
    op.drop_table("log_entries")


def downgrade() -> None:
    """Brings the tables back, empty."""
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
    op.create_index("ix_log_entries_recipe_id", "log_entries", ["recipe_id"])
    op.create_index("ix_log_entries_user_id_day", "log_entries", ["user_id", "day"])
    op.create_table(
        "nutrition_targets",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        *_nutrition(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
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
        sa.Column("in_groceries", sa.Boolean(), nullable=False),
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
