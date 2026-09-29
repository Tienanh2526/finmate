"""add SePay Bank Hub support

Revision ID: a9c4e1f7b2d8
Revises: e7b2f5a9c3d1
Create Date: 2026-08-18 02:00:00.000000

Adds 'sepay_bankhub' to the bankprovider enum (a BankAccount row linked through
Bank Hub's self-service flow — see src/api/bankhub.py — vs the existing 'sepay'
merchant-webhook flow) and `users.bankhub_company_xid`, the Bank Hub company xid
created lazily on a user's first self-service bank link (src/services/bankhub_client.py).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a9c4e1f7b2d8"
down_revision: Union[str, Sequence[str], None] = "e7b2f5a9c3d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TYPE bankprovider ADD VALUE IF NOT EXISTS 'sepay_bankhub'")

    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("bankhub_company_xid", sa.String(length=64), nullable=True))
        batch_op.create_unique_constraint("uq_users_bankhub_company_xid", ["bankhub_company_xid"])


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint("uq_users_bankhub_company_xid", type_="unique")
        batch_op.drop_column("bankhub_company_xid")

    # No-op for the enum value — see e7b2f5a9c3d1: Postgres has no DROP VALUE
    # without a full type rebuild.
