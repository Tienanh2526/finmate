"""add sepay to txsource enum

Revision ID: e7b2f5a9c3d1
Revises: d4e8a2c6f091
Create Date: 2026-08-15 09:30:00.000000

Same gap as a3b7c9d1e2f4 (which added 'ai_agent'): d4e8a2c6f091 added
TxSource.sepay on the Python side and all the new bank-sync columns/table, but
never widened the existing Postgres `txsource` enum type itself — so it silently
worked on SQLite (no real CHECK constraint) and rejected every SePay-synced
INSERT on Postgres with "invalid input value for enum txsource: sepay".
"""
from typing import Sequence, Union

from alembic import op

revision: str = "e7b2f5a9c3d1"
down_revision: Union[str, Sequence[str], None] = "d4e8a2c6f091"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TYPE txsource ADD VALUE IF NOT EXISTS 'sepay'")


def downgrade() -> None:
    # No-op — see a3b7c9d1e2f4: Postgres has no DROP VALUE without a full type rebuild.
    pass
