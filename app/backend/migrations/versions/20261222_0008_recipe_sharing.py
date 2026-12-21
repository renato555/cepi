"""Recipe codes in place of slugs, sharing with people and by link (epic recipe-sharing, T1).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-22
"""

import secrets
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# As in `cepi_api.addresses` when this was written.
CODE_LENGTH = 6
CODE_CHARACTERS = "bcdfghjkmnpqrstvwxz23456789"


def upgrade() -> None:
    op.add_column("recipes", sa.Column("code", sa.String(length=20), nullable=True))
    connection = op.get_bind()
    used: set[str] = set()
    for (recipe_id,) in connection.execute(sa.text("SELECT id FROM recipes")).all():
        while True:
            code = "".join(secrets.choice(CODE_CHARACTERS) for _ in range(CODE_LENGTH))
            if code not in used:
                break
        used.add(code)
        connection.execute(
            sa.text("UPDATE recipes SET code = :code WHERE id = :id"),
            {"code": code, "id": recipe_id},
        )
    op.alter_column("recipes", "code", existing_type=sa.String(length=20), nullable=False)
    op.create_unique_constraint("recipes_code_key", "recipes", ["code"])
    op.drop_constraint("recipes_owner_id_slug_key", "recipes", type_="unique")
    op.create_index(op.f("ix_recipes_owner_id"), "recipes", ["owner_id"], unique=False)
    op.drop_column("recipes", "slug")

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
        "recipe_links",
        sa.Column("recipe_id", sa.Uuid(), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("recipe_id"),
        sa.UniqueConstraint("token"),
    )


def downgrade() -> None:
    """Slugs come back made from the title and the code, not as they were."""
    op.drop_table("recipe_links")
    op.drop_index(op.f("ix_recipe_shares_email"), table_name="recipe_shares")
    op.drop_table("recipe_shares")

    op.add_column("recipes", sa.Column("slug", sa.String(length=200), nullable=True))
    op.execute(
        """
        UPDATE recipes SET slug = concat_ws(
            '-',
            nullif(trim(BOTH '-' FROM
                regexp_replace(left(lower(title), 100), '[^a-z0-9]+', '-', 'g')), ''),
            code
        )
        """
    )
    op.alter_column("recipes", "slug", existing_type=sa.String(length=200), nullable=False)
    op.drop_index(op.f("ix_recipes_owner_id"), table_name="recipes")
    op.create_unique_constraint("recipes_owner_id_slug_key", "recipes", ["owner_id", "slug"])
    op.drop_constraint("recipes_code_key", "recipes", type_="unique")
    op.drop_column("recipes", "code")
