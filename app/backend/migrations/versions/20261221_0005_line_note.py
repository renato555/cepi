"""Ingredient lines get `note`; `text` becomes optional (epic recipe-editor, T1).

New lines are only fields. A line that still has `text` is an old one, shown as it is until it is
converted.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("recipe_ingredients", sa.Column("note", sa.Text(), nullable=True))
    op.alter_column("recipe_ingredients", "text", existing_type=sa.Text(), nullable=True)


def downgrade() -> None:
    """Lines without `text` get a plain one made from their fields; those lines no longer scale."""
    op.execute(
        """
        UPDATE recipe_ingredients
        SET text = concat_ws(' ', amount::float || coalesce('–' || amount_max::float, ''),
                             nullif(unit, 'piece'), item)
                   || coalesce(', ' || note, '')
        WHERE text IS NULL
        """
    )
    op.alter_column("recipe_ingredients", "text", existing_type=sa.Text(), nullable=False)
    op.drop_column("recipe_ingredients", "note")
