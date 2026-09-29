"""add cash accounts

Revision ID: af45c7e93323
Revises: e2a7c4d9f1b3
Create Date: 2026-08-24 13:51:45.832491

Adds `cash_accounts` — a manually self-reported pool of money (cash on hand),
distinct from BankAccount's SePay-synced real accounts. Created lazily per user
(get_or_create_cash_account in src/services/wallet.py) rather than backfilled here
for every existing user, matching how bankhub_company_xid is provisioned. Also adds
`transactions.cash_account_id`, set when a manually-entered transaction is tagged
as cash (TransactionCreate/Update's is_cash flag).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'af45c7e93323'
down_revision: Union[str, Sequence[str], None] = 'e2a7c4d9f1b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "cash_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False, server_default="Tiền mặt"),
        sa.Column("opening_balance", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_cash_account_user"),
    )
    op.create_index("ix_cash_accounts_user_id", "cash_accounts", ["user_id"])

    with op.batch_alter_table("transactions") as batch_op:
        batch_op.add_column(sa.Column("cash_account_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_transactions_cash_account_id", "cash_accounts", ["cash_account_id"], ["id"], ondelete="SET NULL"
        )
        batch_op.create_index("ix_transactions_cash_account_id", ["cash_account_id"])


def downgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_index("ix_transactions_cash_account_id")
        batch_op.drop_constraint("fk_transactions_cash_account_id", type_="foreignkey")
        batch_op.drop_column("cash_account_id")

    op.drop_index("ix_cash_accounts_user_id", table_name="cash_accounts")
    op.drop_table("cash_accounts")
