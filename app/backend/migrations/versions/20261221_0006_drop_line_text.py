"""Ingredient lines are only fields: `text` and `quantity` go (epic recipe-editor, T2).

Refuses to run while a line still has `text`, or has no `item`: its wording would be lost. Such
lines have to be converted first (docs/plans/recipe-editor.md, Solution → Database and conversion).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Checked by the database, in the same transaction as the drop.
    op.execute(
        """
        DO $$
        DECLARE unconverted integer;
        BEGIN
            LOCK TABLE recipe_ingredients;
            SELECT count(*) INTO unconverted FROM recipe_ingredients
            WHERE text IS NOT NULL OR quantity IS NOT NULL OR item IS NULL;
            IF unconverted > 0 THEN
                RAISE EXCEPTION '% ingredient lines are not converted to fields yet', unconverted
                USING HINT = 'See docs/plans/recipe-editor.md, Database and conversion.';
            END IF;
        END $$
        """
    )
    op.drop_column("recipe_ingredients", "text")
    op.drop_column("recipe_ingredients", "quantity")
    op.alter_column("recipe_ingredients", "item", existing_type=sa.Text(), nullable=False)


def downgrade() -> None:
    """The columns come back empty: the old wording is only in a backup."""
    op.alter_column("recipe_ingredients", "item", existing_type=sa.Text(), nullable=True)
    op.add_column("recipe_ingredients", sa.Column("quantity", sa.Text(), nullable=True))
    op.add_column("recipe_ingredients", sa.Column("text", sa.Text(), nullable=True))
