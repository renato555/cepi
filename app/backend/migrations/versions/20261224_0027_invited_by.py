"""Who let someone into CEPI: whoever made the invite link they used.

It isn't known for people who came in before.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("invited_by_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "users_invited_by_id_fkey", "users", "users", ["invited_by_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index("ix_users_invited_by_id", "users", ["invited_by_id"])


def downgrade() -> None:
    op.drop_column("users", "invited_by_id")  # its index and constraint go with it
