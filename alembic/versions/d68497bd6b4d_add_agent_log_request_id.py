"""add agent_logs.request_id (correlation id)

Revision ID: d68497bd6b4d
Revises: 6b6c0954719c
Create Date: 2026-08-12 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd68497bd6b4d'
down_revision: Union[str, Sequence[str], None] = '6b6c0954719c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('agent_logs') as batch_op:
        batch_op.add_column(sa.Column('request_id', sa.String(length=32), nullable=True))
        batch_op.create_index('ix_agent_logs_request_id', ['request_id'])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('agent_logs') as batch_op:
        batch_op.drop_index('ix_agent_logs_request_id')
        batch_op.drop_column('request_id')
