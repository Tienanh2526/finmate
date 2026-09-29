"""add result_transaction_id to audit_logs

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-08-30 07:00:00.000000

Lets an approved "create_transaction" proposal remember which real Transaction row it
produced, so the chat UI can offer a "Xem giao dịch" link straight to that row on the
Transactions page (src/api/proposals.py's approve_proposal sets it at approval time) —
before this there was no way to look up the resulting transaction from the proposal.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: str | Sequence[str] | None = "b2c3d4e5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "audit_logs",
        sa.Column("result_transaction_id", sa.Integer(), sa.ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("audit_logs", "result_transaction_id")
