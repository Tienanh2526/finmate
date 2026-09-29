"""add injection detection flag to agent_logs

Revision ID: f4a8c2e6b1d9
Revises: e60b6b8a1dfe
Create Date: 2026-08-26 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f4a8c2e6b1d9'
down_revision: Union[str, Sequence[str], None] = 'e60b6b8a1dfe'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('agent_logs') as batch_op:
        batch_op.add_column(sa.Column('flagged_injection', sa.Boolean(), nullable=False, server_default=sa.text('false')))
        batch_op.add_column(sa.Column('injection_patterns', sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('agent_logs') as batch_op:
        batch_op.drop_column('injection_patterns')
        batch_op.drop_column('flagged_injection')
