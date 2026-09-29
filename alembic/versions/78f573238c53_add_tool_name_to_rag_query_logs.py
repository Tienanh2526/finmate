"""add tool_name to rag_query_logs

Revision ID: 78f573238c53
Revises: cc4628d0719d
Create Date: 2026-08-19 07:31:19.547600

rag_query_logs now covers research_web (OpenAI web search) in addition to
search_knowledge (local RAG) — see src/db/models.py RagQueryLog. Backfills any
pre-existing rows to 'search_knowledge' since that was the only tool logged
before this migration.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '78f573238c53'
down_revision: Union[str, Sequence[str], None] = 'cc4628d0719d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "rag_query_logs",
        sa.Column("tool_name", sa.String(length=50), nullable=False, server_default="search_knowledge"),
    )
    op.create_index("ix_rag_query_logs_tool_name", "rag_query_logs", ["tool_name"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_rag_query_logs_tool_name", table_name="rag_query_logs")
    op.drop_column("rag_query_logs", "tool_name")
