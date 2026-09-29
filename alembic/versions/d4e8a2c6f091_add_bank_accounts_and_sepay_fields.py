"""add bank_accounts table and SePay sync fields on transactions

Revision ID: d4e8a2c6f091
Revises: c7d9f1a4b8e2
Create Date: 2026-08-15 09:00:00.000000

Adds `bank_accounts` — one row per bank account linked via a payment gateway
(currently SePay) for automatic transaction sync — and the columns on
`transactions` needed to record a bank-synced row: which bank account it came
from, the provider's own transaction id (for idempotency), reference code,
auto-classification confidence/status, and a sanitized raw payload for
reconciliation.

Enum columns are declared inline (sa.Enum(...) right on the Column, same as
111fe118b227's recurring_transactions) rather than pre-created by hand — the
DDL compiler already creates each Postgres enum type with its own checkfirst
on first use; calling .create() ourselves first only makes it try twice in the
same transaction and fail with "type already exists".

The new `uq_transaction_source_external_id` partial unique index only applies
where `external_transaction_id IS NOT NULL`, so existing manual/csv/ocr/ai_agent
rows (which never set it) are unaffected — same pattern as the personal-category
partial indexes in c7d9f1a4b8e2.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d4e8a2c6f091"
down_revision: Union[str, Sequence[str], None] = "c7d9f1a4b8e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bank_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.Enum("sepay", name="bankprovider"), nullable=False, server_default="sepay"),
        sa.Column("bank_name", sa.String(length=100), nullable=False),
        sa.Column("account_number_masked", sa.String(length=30), nullable=False),
        sa.Column("account_number_hash", sa.String(length=64), nullable=False),
        sa.Column("sepay_bank_account_id", sa.String(length=64), nullable=False),
        sa.Column("current_balance", sa.Integer(), nullable=True),
        sa.Column("balance_source", sa.Enum("real", "estimated", name="balancesource"), nullable=True),
        sa.Column(
            "connection_status",
            sa.Enum("connected", "disconnected", "error", name="bankconnectionstatus"),
            nullable=False,
            server_default="connected",
        ),
        sa.Column("last_synced_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.UniqueConstraint("provider", "sepay_bank_account_id", name="uq_bank_account_provider_sepay_id"),
    )
    op.create_index("ix_bank_accounts_user_id", "bank_accounts", ["user_id"])
    op.create_index("ix_bank_accounts_account_number_hash", "bank_accounts", ["account_number_hash"])

    # Unlike op.create_table above, batch_alter_table's ADD COLUMN does not
    # auto-create a new Postgres enum type on first use — it has to already exist.
    classification_status_type = sa.Enum(
        "classified", "needs_review", "failed", "skipped", name="classificationstatus"
    )
    classification_status_type.create(op.get_bind(), checkfirst=True)

    with op.batch_alter_table("transactions") as batch_op:
        batch_op.add_column(sa.Column("bank_account_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("external_transaction_id", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("reference_code", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("classification_confidence", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("classification_status", classification_status_type, nullable=True))
        batch_op.add_column(sa.Column("raw_payload", sa.Text(), nullable=True))
        batch_op.create_foreign_key(
            "fk_transactions_bank_account_id", "bank_accounts", ["bank_account_id"], ["id"], ondelete="SET NULL"
        )
        batch_op.create_index("ix_transactions_bank_account_id", ["bank_account_id"])

    op.execute(
        "CREATE UNIQUE INDEX uq_transaction_source_external_id ON transactions (source, external_transaction_id) "
        "WHERE external_transaction_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_transaction_source_external_id")

    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_index("ix_transactions_bank_account_id")
        batch_op.drop_constraint("fk_transactions_bank_account_id", type_="foreignkey")
        batch_op.drop_column("raw_payload")
        batch_op.drop_column("classification_status")
        batch_op.drop_column("classification_confidence")
        batch_op.drop_column("reference_code")
        batch_op.drop_column("external_transaction_id")
        batch_op.drop_column("bank_account_id")

    op.drop_index("ix_bank_accounts_account_number_hash", table_name="bank_accounts")
    op.drop_index("ix_bank_accounts_user_id", table_name="bank_accounts")
    op.drop_table("bank_accounts")

    bind = op.get_bind()
    sa.Enum(name="classificationstatus").drop(bind, checkfirst=True)
    sa.Enum(name="bankconnectionstatus").drop(bind, checkfirst=True)
    sa.Enum(name="balancesource").drop(bind, checkfirst=True)
    sa.Enum(name="bankprovider").drop(bind, checkfirst=True)
