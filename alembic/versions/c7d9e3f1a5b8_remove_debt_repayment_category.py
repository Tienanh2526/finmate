"""remove debt/repayment default category

Revision ID: c7d9e3f1a5b8
Revises: d31ba67b5687
Create Date: 2026-08-23 15:00:00.000000

Removes the "Trả nợ/mượn bạn bè" default category added by
b4c8e2f9a1d3_add_debt_repayment_category — per user request, this default
category is being retired. Any transaction still pointing at it (category_id
nullable per Transaction.category_id, see src/db/models.py) has its category
cleared to "uncategorized" rather than being deleted, so historical
transactions are never silently dropped by this migration.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c7d9e3f1a5b8"
down_revision: Union[str, Sequence[str], None] = "d31ba67b5687"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NAME = "Trả nợ/mượn bạn bè"
TYPE = "chi"


def _categories_table() -> sa.Table:
    return sa.table(
        "categories",
        sa.column("id", sa.Integer()),
        sa.column("name", sa.String(100)),
        sa.column("type", sa.Enum("chi", "thu", name="txtype")),
        sa.column("is_default", sa.Boolean()),
    )


def _transactions_table() -> sa.Table:
    return sa.table(
        "transactions",
        sa.column("category_id", sa.Integer()),
    )


def upgrade() -> None:
    categories = _categories_table()
    connection = op.get_bind()
    category_id = connection.execute(
        sa.select(categories.c.id).where(
            categories.c.name == NAME, categories.c.type == TYPE, categories.c.is_default.is_(True)
        )
    ).scalar()
    if category_id is None:
        return

    transactions = _transactions_table()
    op.execute(transactions.update().where(transactions.c.category_id == category_id).values(category_id=None))
    op.execute(categories.delete().where(categories.c.id == category_id))


def downgrade() -> None:
    categories = _categories_table()
    connection = op.get_bind()
    existing = connection.execute(
        sa.select(categories.c.name).where(categories.c.name == NAME, categories.c.type == TYPE)
    ).first()
    if existing is None:
        op.bulk_insert(
            sa.table(
                "categories",
                sa.column("name", sa.String(100)),
                sa.column("icon", sa.String(16)),
                sa.column("color", sa.String(16)),
                sa.column("type", sa.Enum("chi", "thu", name="txtype")),
                sa.column("is_default", sa.Boolean()),
            ),
            [{"name": NAME, "icon": "🤝", "color": "#64748b", "type": TYPE, "is_default": True}],
        )
