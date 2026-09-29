"""add widget_json to chat_messages

Revision ID: 382859b116ea
Revises: dc12ce915fc8
Create Date: 2026-08-22 19:30:00.000000

Persists the one UI widget (chart/dashboard/budget card/goal simulation/transaction
list or detail) an AI chat message rendered, so reloading chat history shows it again
instead of only the surrounding text — same reasoning as the existing `proposal_id`
column, just for visual widgets instead of HITL proposals.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '382859b116ea'
down_revision: Union[str, Sequence[str], None] = 'dc12ce915fc8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("chat_messages", sa.Column("widget_json", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("chat_messages", "widget_json")
