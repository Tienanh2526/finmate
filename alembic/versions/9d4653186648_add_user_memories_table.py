"""add user_memories table

Revision ID: 9d4653186648
Revises: e7b2f5a9c3d1
Create Date: 2026-08-17 14:39:54.769530

Durable qualitative facts about a user, remembered across conversations beyond
the ~20-message replay window (see src/db/models.py UserMemory). Written by the
agent's remember_preference tool, never a financial number — those are always
recomputed from real transaction data. No back-reference list on `users` (same
precedent as recurring_transactions/audit_logs/agent_logs) since it's always
queried directly by user_id, never navigated via a User object.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '9d4653186648'
down_revision: Union[str, Sequence[str], None] = 'e7b2f5a9c3d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "user_memories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("content", sa.String(length=300), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_user_memories_user_id", "user_memories", ["user_id"])
    op.create_index("ix_user_memories_created_at", "user_memories", ["created_at"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_user_memories_created_at", table_name="user_memories")
    op.drop_index("ix_user_memories_user_id", table_name="user_memories")
    op.drop_table("user_memories")
