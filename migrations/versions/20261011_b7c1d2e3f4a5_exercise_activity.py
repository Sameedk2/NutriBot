"""exercise activity key

Revision ID: b7c1d2e3f4a5
Revises: af4eaddde86a
Create Date: 2026-10-11 06:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7c1d2e3f4a5"
down_revision: str | None = "af4eaddde86a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("exercise_entries", sa.Column("activity", sa.String(length=40), nullable=True))


def downgrade() -> None:
    op.drop_column("exercise_entries", "activity")
