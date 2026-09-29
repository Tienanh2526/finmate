"""add ai_agent to txsource enum

Revision ID: a3b7c9d1e2f4
Revises: f1a2b3c4d5e6
Create Date: 2026-08-14 02:00:00.000000

The `transactions.source` column's original migration (f7dfc4d4e594) only declared
3 of TxSource's 4 Python enum members ('manual', 'csv_import', 'ocr' — missing
'ai_agent'). SQLite never enforced this (no real CHECK constraint got created), so the
AI-agent-created-transaction feature has worked fine there since day one — but
Postgres's native enum type does enforce it strictly, rejecting any 'ai_agent' row.
"""
from typing import Sequence, Union

from alembic import op

revision: str = 'a3b7c9d1e2f4'
down_revision: Union[str, Sequence[str], None] = 'f1a2b3c4d5e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == 'postgresql':
        op.execute("ALTER TYPE txsource ADD VALUE IF NOT EXISTS 'ai_agent'")
    # SQLite has no native enum type to fix — nothing to do there.


def downgrade() -> None:
    # No-op: Postgres has no DROP VALUE, and removing it would require rebuilding the
    # type (rename/recreate/recast/drop, see c8e4a1f6b930) while first proving no row
    # actually uses 'ai_agent' — not worth it for a value the app has always written.
    pass
