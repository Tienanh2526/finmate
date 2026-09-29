"""add citations_json to chat_messages

Revision ID: d31ba67b5687
Revises: 382859b116ea
Create Date: 2026-08-22 20:15:00.000000

Persists the web/knowledge-base citations an AI chat message cited, so reloading chat
history re-shows them in the "Nguồn tham khảo" sidebar instead of going empty — same
reasoning as the widget_json column added in 382859b116ea, just for citations instead
of the one UI widget.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd31ba67b5687'
down_revision: Union[str, Sequence[str], None] = '382859b116ea'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("chat_messages", sa.Column("citations_json", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("chat_messages", "citations_json")
