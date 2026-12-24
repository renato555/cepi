"""The language of the app for a person, and the one a recipe is written in (epic languages).

Until now everything was in English.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("users", "recipes"):
        op.add_column(
            table, sa.Column("language", sa.String(2), server_default="en", nullable=False)
        )


def downgrade() -> None:
    for table in ("users", "recipes"):
        op.drop_column(table, "language")
