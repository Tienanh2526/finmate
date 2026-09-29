"""add cost/token-split to agent_logs, agent_tool_calls table, chat_messages.feedback

Revision ID: 6b6c0954719c
Revises: c8e4a1f6b930
Create Date: 2026-08-12 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6b6c0954719c'
down_revision: Union[str, Sequence[str], None] = 'c8e4a1f6b930'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('agent_logs') as batch_op:
        batch_op.add_column(sa.Column('prompt_tokens', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('completion_tokens', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('cost_usd', sa.Float(), nullable=True))

    with op.batch_alter_table('chat_messages') as batch_op:
        batch_op.add_column(sa.Column('feedback', sa.String(length=4), nullable=True))

    op.create_table(
        'agent_tool_calls',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('agent_log_id', sa.Integer(), sa.ForeignKey('agent_logs.id', ondelete='CASCADE'), nullable=False),
        sa.Column('tool_name', sa.String(length=100), nullable=False),
        sa.Column('duration_ms', sa.Integer(), nullable=False),
        sa.Column('success', sa.Boolean(), nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_agent_tool_calls_agent_log_id', 'agent_tool_calls', ['agent_log_id'])
    op.create_index('ix_agent_tool_calls_tool_name', 'agent_tool_calls', ['tool_name'])
    op.create_index('ix_agent_tool_calls_created_at', 'agent_tool_calls', ['created_at'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_agent_tool_calls_created_at', table_name='agent_tool_calls')
    op.drop_index('ix_agent_tool_calls_tool_name', table_name='agent_tool_calls')
    op.drop_index('ix_agent_tool_calls_agent_log_id', table_name='agent_tool_calls')
    op.drop_table('agent_tool_calls')

    with op.batch_alter_table('chat_messages') as batch_op:
        batch_op.drop_column('feedback')

    with op.batch_alter_table('agent_logs') as batch_op:
        batch_op.drop_column('cost_usd')
        batch_op.drop_column('completion_tokens')
        batch_op.drop_column('prompt_tokens')
