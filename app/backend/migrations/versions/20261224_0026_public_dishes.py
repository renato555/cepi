"""Public recipes belong to CEPI, one for each language of a dish (epic public-collection).

What someone had published becomes an ordinary recipe of theirs.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "public_dishes",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column(
            "published_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.drop_column("recipes", "published_at")
    op.alter_column("recipes", "owner_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("recipes", sa.Column("dish_key", sa.String(100), nullable=True))
    op.create_foreign_key(
        "recipes_dish_key_fkey",
        "recipes",
        "public_dishes",
        ["dish_key"],
        ["key"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        "recipes_dish_key_language_key", "recipes", ["dish_key", "language"]
    )
    op.create_check_constraint(
        "ck_recipes_owner_or_dish", "recipes", "num_nonnulls(owner_id, dish_key) = 1"
    )


def downgrade() -> None:
    # They have no owner to give them to.
    op.execute("DELETE FROM recipes WHERE owner_id IS NULL")
    op.drop_constraint("ck_recipes_owner_or_dish", "recipes")
    op.drop_column("recipes", "dish_key")  # its constraints go with it
    op.alter_column("recipes", "owner_id", existing_type=sa.Uuid(), nullable=False)
    op.add_column("recipes", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.drop_table("public_dishes")
