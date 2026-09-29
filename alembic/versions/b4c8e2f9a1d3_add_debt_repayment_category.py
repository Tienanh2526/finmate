"""add debt/repayment category

Revision ID: b4c8e2f9a1d3
Revises: a3b7c9d1e2f4
Create Date: 2026-08-14 08:30:00.000000

Adds "Trả nợ/mượn bạn bè" as a default chi category — money lent to or repaid by
another person is a common real transaction type (the agent's wallet-transfer-to-person
ask-back flow suggests exactly this as an option, so it needs to actually exist to be
selectable). Idempotent like e81c72a5b4f0: inserts only if the (name, type) pair is
missing, so re-running or running against a DB that already has it is a no-op.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b4c8e2f9a1d3"
down_revision: Union[str, Sequence[str], None] = "a3b7c9d1e2f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NAME = "Trả nợ/mượn bạn bè"
TYPE = "chi"


def _categories_table() -> sa.Table:
    return sa.table(
        "categories",
        sa.column("name", sa.String(100)),
        sa.column("icon", sa.String(16)),
        sa.column("color", sa.String(16)),
        sa.column("type", sa.Enum("chi", "thu", name="txtype")),
        sa.column("is_default", sa.Boolean()),
    )


def upgrade() -> None:
    categories = _categories_table()
    connection = op.get_bind()
    existing = connection.execute(
        sa.select(categories.c.name).where(categories.c.name == NAME, categories.c.type == TYPE)
    ).first()
    if existing is None:
        op.bulk_insert(categories, [{"name": NAME, "icon": "🤝", "color": "#64748b", "type": TYPE, "is_default": True}])


def downgrade() -> None:
    categories = _categories_table()
    op.execute(
        categories.delete().where(
            sa.and_(categories.c.name == NAME, categories.c.type == TYPE, categories.c.is_default.is_(True))
        )
    )
