"""Ingredient lines in a table of their own, servings as a whole number (epic
structured-ingredients, T2).

Existing lines move over with only their text; servings become the lower number of a range.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "recipe_ingredients",
        sa.Column("recipe_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("group_name", sa.Text(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Text(), nullable=True),
        sa.Column("item", sa.Text(), nullable=True),
        sa.Column("amount", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("amount_max", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("unit", sa.String(length=20), nullable=True),
        sa.Column("optional", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("recipe_id", "position"),
    )
    # An entry is a line (string) or a {"group": str, "items": [str]} object.
    op.execute(
        """
        INSERT INTO recipe_ingredients (recipe_id, position, group_name, text)
        SELECT r.id,
               row_number() OVER (PARTITION BY r.id ORDER BY e.n, line.n) - 1,
               CASE WHEN jsonb_typeof(e.entry) = 'object' THEN e.entry ->> 'group' END,
               line.text
        FROM recipes r
        CROSS JOIN LATERAL jsonb_array_elements(r.ingredients) WITH ORDINALITY AS e(entry, n)
        CROSS JOIN LATERAL jsonb_array_elements_text(
            CASE WHEN jsonb_typeof(e.entry) = 'object' THEN e.entry -> 'items'
                 ELSE jsonb_build_array(e.entry) END
        ) WITH ORDINALITY AS line(text, n)
        """
    )
    op.drop_column("recipes", "ingredients")
    # The first number in the text; text without one stops the migration (NOT NULL).
    op.alter_column(
        "recipes",
        "servings",
        type_=sa.Integer(),
        existing_type=sa.Text(),
        existing_nullable=False,
        postgresql_using="substring(servings from '[0-9]+')::integer",
    )


def downgrade() -> None:
    """Back to text lines; the structured fields are lost."""
    op.alter_column(
        "recipes",
        "servings",
        type_=sa.Text(),
        existing_type=sa.Integer(),
        existing_nullable=False,
        postgresql_using="servings::text",
    )
    op.add_column(
        "recipes",
        sa.Column(
            "ingredients",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )
    # Neighbouring lines of one group share `run`; every ungrouped line is an entry of its own.
    op.execute(
        """
        WITH numbered AS (
            SELECT *, position - row_number() OVER (
                PARTITION BY recipe_id, group_name ORDER BY position
            ) AS run
            FROM recipe_ingredients
        ), entries AS (
            SELECT recipe_id, min(position) AS position,
                   jsonb_build_object(
                       'group', group_name, 'items', jsonb_agg(text ORDER BY position)
                   ) AS entry
            FROM numbered WHERE group_name IS NOT NULL
            GROUP BY recipe_id, group_name, run
            UNION ALL
            SELECT recipe_id, position, to_jsonb(text)
            FROM numbered WHERE group_name IS NULL
        )
        UPDATE recipes SET ingredients = whole.ingredients
        FROM (
            SELECT recipe_id, jsonb_agg(entry ORDER BY position) AS ingredients
            FROM entries GROUP BY recipe_id
        ) AS whole
        WHERE whole.recipe_id = recipes.id
        """
    )
    op.alter_column("recipes", "ingredients", server_default=None)
    op.drop_table("recipe_ingredients")
