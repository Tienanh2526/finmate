"""add personal categories (categories.user_id)

Revision ID: c7d9f1a4b8e2
Revises: b4c8e2f9a1d3
Create Date: 2026-08-14 09:00:00.000000

Adds a nullable `user_id` to `categories`: NULL stays the existing global/admin-managed
category (unchanged behavior), non-NULL is a personal category visible only to that
user — created either directly by the user or proposed by the AI agent via HITL.

Replaces the old flat (name, type) unique constraint with two partial unique indexes,
since two different users (or a user and the global set) must be allowed to reuse the
same category name — something a single flat constraint can't express.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c7d9f1a4b8e2"
down_revision: Union[str, Sequence[str], None] = "b4c8e2f9a1d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("categories") as batch_op:
        batch_op.add_column(sa.Column("user_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_categories_user_id", "users", ["user_id"], ["id"], ondelete="CASCADE")
        batch_op.create_index("ix_categories_user_id", ["user_id"])
        batch_op.drop_constraint("uq_category_name_type", type_="unique")

    op.execute("CREATE UNIQUE INDEX uq_category_global_name_type ON categories (name, type) WHERE user_id IS NULL")
    op.execute(
        "CREATE UNIQUE INDEX uq_category_personal_user_name_type ON categories (user_id, name, type) "
        "WHERE user_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_category_personal_user_name_type")
    op.execute("DROP INDEX IF EXISTS uq_category_global_name_type")

    with op.batch_alter_table("categories") as batch_op:
        batch_op.create_unique_constraint("uq_category_name_type", ["name", "type"])
        batch_op.drop_index("ix_categories_user_id")
        batch_op.drop_constraint("fk_categories_user_id", type_="foreignkey")
        batch_op.drop_column("user_id")
