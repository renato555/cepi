"""Households, one for every person, and invitations to them (epic households, T1).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "households",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    # Everyone who is there already gets a household of their own.
    op.add_column("users", sa.Column("household_id", sa.Uuid(), nullable=True))
    op.execute("UPDATE users SET household_id = gen_random_uuid()")
    op.execute("INSERT INTO households (id) SELECT household_id FROM users")
    op.alter_column("users", "household_id", existing_type=sa.Uuid(), nullable=False)
    op.create_foreign_key(
        "users_household_id_fkey", "users", "households", ["household_id"], ["id"]
    )
    op.create_index(op.f("ix_users_household_id"), "users", ["household_id"], unique=False)

    op.create_table(
        "household_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("household_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("invited_by_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invited_by_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("household_id", "email"),
    )
    op.create_index(
        op.f("ix_household_invitations_email"), "household_invitations", ["email"], unique=False
    )
    op.create_index(
        op.f("ix_household_invitations_invited_by_id"),
        "household_invitations",
        ["invited_by_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("household_invitations")
    op.drop_index(op.f("ix_users_household_id"), table_name="users")
    op.drop_constraint("users_household_id_fkey", "users", type_="foreignkey")
    op.drop_column("users", "household_id")
    op.drop_table("households")
