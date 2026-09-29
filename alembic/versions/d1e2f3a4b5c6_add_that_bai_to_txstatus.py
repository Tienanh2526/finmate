"""add that_bai to txstatus enum

Revision ID: d1e2f3a4b5c6
Revises: 29dd7f8e55cd
Create Date: 2026-08-28 10:00:00.000000

Adds the 'that_bai' (failed) member to TxStatus, alongside the existing 'hoan_thanh'/
'cho_xu_ly'. No creation path writes it yet (SePay/manual/CSV/OCR/AI all create rows as
'hoan_thanh' immediately) — this is infrastructure ahead of an active-payment feature
(e.g. topping up via a real payment gateway), not something any current flow reaches.
Same reason as a3b7c9d1e2f4: Postgres's native enum type enforces membership strictly,
SQLite doesn't need this since it has no real enum constraint.
"""
from typing import Sequence, Union

from alembic import op

revision: str = 'd1e2f3a4b5c6'
down_revision: Union[str, Sequence[str], None] = '29dd7f8e55cd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == 'postgresql':
        op.execute("ALTER TYPE txstatus ADD VALUE IF NOT EXISTS 'that_bai'")


def downgrade() -> None:
    # No-op: Postgres has no DROP VALUE without a full type rebuild (see a3b7c9d1e2f4).
    pass
