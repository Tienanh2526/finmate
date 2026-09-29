"""add subscriptions

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-08-29 09:00:00.000000

Introduces `subscriptions` — one row per user tracking their plan tier
(free/plus/pro). No payment gateway is wired up yet; tiers are set by hand
(demo seed data, or an admin endpoint). Backfills every existing user to
`free` so downstream code (quota checks, `_resolve_chat_route`) can always
assume a row exists rather than special-casing NULL.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f3a4b5c6d7e8"
down_revision: Union[str, Sequence[str], None] = "e2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tier", sa.Enum("free", "plus", "pro", name="subscriptiontier"), nullable=False, server_default="free"),
        sa.Column("status", sa.Enum("active", "expired", name="subscriptionstatus"), nullable=False, server_default="active"),
        sa.Column("current_period_end", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"])
    op.create_unique_constraint("uq_subscription_user", "subscriptions", ["user_id"])

    connection = op.get_bind()
    users = sa.table("users", sa.column("id", sa.Integer()))
    subscriptions = sa.table(
        "subscriptions",
        sa.column("user_id", sa.Integer()),
        sa.column("tier", sa.Enum("free", "plus", "pro", name="subscriptiontier")),
        sa.column("status", sa.Enum("active", "expired", name="subscriptionstatus")),
    )
    user_ids = connection.execute(sa.select(users.c.id)).scalars().all()
    if user_ids:
        op.bulk_insert(
            subscriptions,
            [{"user_id": uid, "tier": "free", "status": "active"} for uid in user_ids],
        )


def downgrade() -> None:
    op.drop_constraint("uq_subscription_user", "subscriptions", type_="unique")
    op.drop_index("ix_subscriptions_user_id", table_name="subscriptions")
    op.drop_table("subscriptions")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TYPE IF EXISTS subscriptiontier")
        op.execute("DROP TYPE IF EXISTS subscriptionstatus")
