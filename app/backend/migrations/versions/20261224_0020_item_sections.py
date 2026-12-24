"""The shop section a household chose goes by an item's name and outlives the item.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "item_sections",
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("section", sa.String(length=30), nullable=False),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("household_id", "name"),
    )
    op.execute(
        "INSERT INTO item_sections (household_id, name, section)"
        " SELECT household_id, name, section FROM groceries"
        " WHERE section IS NOT NULL AND removed_at IS NULL"
    )
    op.drop_column("groceries", "section")


def downgrade() -> None:
    op.add_column("groceries", sa.Column("section", sa.String(length=30), nullable=True))
    op.execute(
        "UPDATE groceries g SET section = s.section FROM item_sections s"
        " WHERE s.household_id = g.household_id AND s.name = g.name"
    )
    op.drop_table("item_sections")
