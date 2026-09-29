"""add subscription upgrade requests

Revision ID: 03d5e8a00a50
Revises: f3a4b5c6d7e8
Create Date: 2026-08-29 15:30:00.000000

Introduces `subscription_upgrade_requests` — a user asking for a paid tier
since there's still no real checkout flow (see the `subscriptions` migration).
An admin sees pending requests and grants them via the existing
PUT /admin/users/{id}/subscription endpoint, which auto-resolves the matching
request rather than needing a separate approve/reject endpoint.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "03d5e8a00a50"
down_revision: Union[str, Sequence[str], None] = "f3a4b5c6d7e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # subscriptiontier/approvalstatus already exist as Postgres enum types (created by
    # earlier migrations) -- postgresql.ENUM(create_type=False) reuses them by name
    # instead of trying (and failing) to CREATE TYPE a second time. On SQLite (tests),
    # a plain sa.Enum -> VARCHAR + CHECK constraint, no type-reuse concept applies.
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    tier_type = (
        postgresql.ENUM("free", "plus", "pro", name="subscriptiontier", create_type=False)
        if is_postgres else sa.Enum("free", "plus", "pro", name="subscriptiontier")
    )
    status_type = (
        postgresql.ENUM("approved", "rejected", "pending", name="approvalstatus", create_type=False)
        if is_postgres else sa.Enum("approved", "rejected", "pending", name="approvalstatus")
    )

    op.create_table(
        "subscription_upgrade_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_tier", tier_type, nullable=False),
        sa.Column("status", status_type, nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_subscription_upgrade_requests_user_id", "subscription_upgrade_requests", ["user_id"])
    op.create_index("ix_subscription_upgrade_requests_status", "subscription_upgrade_requests", ["status"])


def downgrade() -> None:
    op.drop_index("ix_subscription_upgrade_requests_status", table_name="subscription_upgrade_requests")
    op.drop_index("ix_subscription_upgrade_requests_user_id", table_name="subscription_upgrade_requests")
    op.drop_table("subscription_upgrade_requests")
