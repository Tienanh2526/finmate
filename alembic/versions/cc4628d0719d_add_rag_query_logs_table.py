"""add rag query logs table

Revision ID: cc4628d0719d
Revises: f33c040f0688
Create Date: 2026-08-18 15:47:46.628208

One search_knowledge (local RAG) call's query and outcome per row (see
src/db/models.py RagQueryLog). Exists because search_knowledge fails soft — a
zero-result call still registers as a *successful* agent_tool_calls row, so
that table alone can't answer "did retrieval actually find anything" or "which
real queries return nothing" (a knowledge-base content gap). No back-reference
on agent_logs, same precedent as agent_tool_calls: always queried directly by
agent_log_id or independently by created_at, never navigated via an AgentLog
object.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'cc4628d0719d'
down_revision: Union[str, Sequence[str], None] = 'f33c040f0688'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "rag_query_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("agent_log_id", sa.Integer(), sa.ForeignKey("agent_logs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("query", sa.String(length=500), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("cited_titles", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_rag_query_logs_agent_log_id", "rag_query_logs", ["agent_log_id"])
    op.create_index("ix_rag_query_logs_created_at", "rag_query_logs", ["created_at"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_rag_query_logs_created_at", table_name="rag_query_logs")
    op.drop_index("ix_rag_query_logs_agent_log_id", table_name="rag_query_logs")
    op.drop_table("rag_query_logs")
