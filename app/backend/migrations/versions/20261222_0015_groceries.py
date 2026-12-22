"""Pantry and shopping list become the groceries, a planned meal remembers only that it was added to
them, and sharing by email address goes (epic simplify, T1).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# What was on a list, with everything that asked for it added up by unit. Its note comes before the
# pantry's; both stay when there is room.
_TO_BUY = """
INSERT INTO groceries (id, household_id, name, to_buy, amounts, note, section, version, changed_at)
SELECT i.id, i.household_id, i.name, true,
  COALESCE(
    (SELECT jsonb_object_agg(unit, amount) FROM (
      SELECT unit, sum(amount) AS amount FROM (
        SELECT key AS unit, value::float8 AS amount FROM jsonb_each_text(i.own)
        UNION ALL
        SELECT n.unit, n.needed - n.got
        FROM shopping_meal_needs n JOIN shopping_meals m USING (meal_id)
        WHERE m.household_id = i.household_id AND n.name = i.name AND NOT n.left_out
      ) AS parts
      WHERE unit <> '' AND amount > 1e-6
      GROUP BY unit
    ) AS units),
    '{}'
  ),
  CASE
    WHEN i.note = '' THEN COALESCE(p.note, '')
    WHEN COALESCE(p.note, '') IN ('', i.note) OR length(i.note || '; ' || p.note) > 100 THEN i.note
    ELSE i.note || '; ' || p.note
  END,
  c.section, i.version, COALESCE(p.changed_at, now())
FROM shopping_items i
LEFT JOIN pantry_items p USING (household_id, name)
LEFT JOIN shopping_choices c USING (household_id, name)
"""

_FROM_PANTRY = """
INSERT INTO groceries (id, household_id, name, to_buy, amounts, note, section, version, changed_at)
SELECT gen_random_uuid(), p.household_id, p.name, p.state <> 'in stock', '{}', p.note, c.section, 1,
  p.changed_at
FROM pantry_items p
LEFT JOIN shopping_choices c USING (household_id, name)
WHERE NOT EXISTS (
  SELECT FROM groceries g WHERE g.household_id = p.household_id AND g.name = p.name
)
"""


def upgrade() -> None:
    op.create_table(
        "groceries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("to_buy", sa.Boolean(), nullable=False),
        sa.Column("amounts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("section", sa.String(length=30), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("bought", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("bought_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "CASE WHEN to_buy THEN bought IS NULL ELSE amounts = '{}' END",
            name="ck_groceries_amounts",
        ),
        sa.CheckConstraint("(bought IS NULL) = (bought_at IS NULL)", name="ck_groceries_bought"),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_groceries_household_id_name",
        "groceries",
        ["household_id", "name"],
        unique=True,
        postgresql_where=sa.text("removed_at IS NULL"),
    )
    op.execute(_TO_BUY)
    op.execute(_FROM_PANTRY)

    op.add_column(
        "planned_meals",
        sa.Column("in_groceries", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("planned_meals", "in_groceries", server_default=None)
    op.execute(
        "UPDATE planned_meals SET in_groceries = true"
        " WHERE id IN (SELECT meal_id FROM shopping_meals)"
    )

    op.drop_table("shopping_choices")
    op.drop_table("shopping_meal_needs")
    op.drop_table("shopping_meals")
    op.drop_table("removed_shopping_items")
    op.drop_table("shopping_items")
    op.drop_table("pantry_items")
    op.drop_table("recipe_shares")


def downgrade() -> None:
    """What the groceries don't know comes back empty or as a guess: shares, what each meal needed,
    and where things are kept."""
    op.create_table(
        "recipe_shares",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("recipe_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("recipe_id", "email"),
    )
    op.create_index(op.f("ix_recipe_shares_email"), "recipe_shares", ["email"], unique=False)
    op.create_table(
        "pantry_items",
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("place", sa.String(length=10), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("household_id", "name"),
    )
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
        " SELECT id, household_id, name, true, false, amounts, note, false, version"
        " FROM groceries WHERE to_buy AND removed_at IS NULL"
    )
    op.execute(
        "INSERT INTO pantry_items"
        " SELECT household_id, name, 'in stock', 'cupboard', note, changed_at"
        " FROM groceries WHERE NOT to_buy AND removed_at IS NULL"
    )
    op.execute(
        "INSERT INTO shopping_choices (household_id, name, section)"
        " SELECT household_id, name, section"
        " FROM groceries WHERE section IS NOT NULL AND removed_at IS NULL"
    )
    op.execute(
        "INSERT INTO shopping_meals"
        " SELECT id, household_id, day, title"
        " FROM planned_meals WHERE in_groceries AND removed_at IS NULL"
    )
    op.drop_column("planned_meals", "in_groceries")
    op.drop_table("groceries")
