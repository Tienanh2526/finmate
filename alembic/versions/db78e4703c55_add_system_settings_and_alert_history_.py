"""add system settings and alert history tables

Revision ID: db78e4703c55
Revises: 78f573238c53
Create Date: 2026-08-19 20:05:22.878181

system_settings: generic admin-toggleable key/value config checked live on every
request that cares (unlike .env, which only takes effect on redeploy) — created for
the AI chat kill switch, key='chat_enabled'. A missing row means "not overridden",
so callers must fail open to normal operation.

alert_history: one row per ops-alert state transition (fired/cleared), not one row
per scheduler tick — see src/db/models.py AlertHistory and src/services/alerts.py.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'db78e4703c55'
down_revision: Union[str, Sequence[str], None] = '78f573238c53'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=100), primary_key=True),
        sa.Column("value", sa.String(length=500), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )

    op.create_table(
        "alert_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(length=50), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("event", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("threshold", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(length=20), nullable=True),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_alert_history_key", "alert_history", ["key"])
    op.create_index("ix_alert_history_created_at", "alert_history", ["created_at"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_alert_history_created_at", table_name="alert_history")
    op.drop_index("ix_alert_history_key", table_name="alert_history")
    op.drop_table("alert_history")
    op.drop_table("system_settings")
