"""seed default transaction categories

Revision ID: e81c72a5b4f0
Revises: d6f3a2c91470

The application needs these system categories even when demo data is not used.
This data migration is idempotent: it inserts only missing (name, type) pairs.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e81c72a5b4f0"
down_revision: Union[str, Sequence[str], None] = "d6f3a2c91470"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DEFAULT_CATEGORIES = (
    {"name": "Ăn uống", "icon": "🍜", "color": "#f59e0b", "type": "chi", "is_default": True},
    {"name": "Di chuyển", "icon": "🚗", "color": "#3b82f6", "type": "chi", "is_default": True},
    {"name": "Mua sắm", "icon": "🛍️", "color": "#8b5cf6", "type": "chi", "is_default": True},
    {"name": "Hóa đơn", "icon": "💡", "color": "#06b6d4", "type": "chi", "is_default": True},
    {"name": "Giải trí", "icon": "🎮", "color": "#f43f5e", "type": "chi", "is_default": True},
    {"name": "Sức khỏe", "icon": "🏥", "color": "#10b981", "type": "chi", "is_default": True},
    {"name": "Khác", "icon": "📦", "color": "#94a3b8", "type": "chi", "is_default": True},
    {"name": "Lương", "icon": "💰", "color": "#10b981", "type": "thu", "is_default": True},
    {"name": "Thưởng", "icon": "🎁", "color": "#f59e0b", "type": "thu", "is_default": True},
    {"name": "Đầu tư", "icon": "📈", "color": "#14b8a6", "type": "thu", "is_default": True},
    {"name": "Thu nhập khác", "icon": "💵", "color": "#22c55e", "type": "thu", "is_default": True},
)


def _categories_table() -> sa.Table:
    return sa.table(
        "categories",
        sa.column("name", sa.String(100)),
        sa.column("icon", sa.String(16)),
        sa.column("color", sa.String(16)),
        # Must match the real column's type, not just its storage shape: Postgres's
        # actual `categories.type` is a native "txtype" enum, and asyncpg won't
        # implicitly cast a plain VARCHAR bind parameter to it (SQLite doesn't care
        # either way, since it has no native enum type).
        sa.column("type", sa.Enum("chi", "thu", name="txtype")),
        sa.column("is_default", sa.Boolean()),
    )


def upgrade() -> None:
    categories = _categories_table()
    connection = op.get_bind()
    existing = set(connection.execute(sa.select(categories.c.name, categories.c.type)).all())
    missing = [row for row in DEFAULT_CATEGORIES if (row["name"], row["type"]) not in existing]
    if missing:
        op.bulk_insert(categories, missing)


def downgrade() -> None:
    categories = _categories_table()
    for row in DEFAULT_CATEGORIES:
        op.execute(
            categories.delete().where(
                sa.and_(
                    categories.c.name == row["name"],
                    categories.c.type == row["type"],
                    categories.c.is_default.is_(True),
                )
            )
        )
