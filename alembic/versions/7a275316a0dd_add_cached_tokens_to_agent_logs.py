"""add cached_tokens to agent_logs

Revision ID: 7a275316a0dd
Revises: c3a7e9f2b5d6
Create Date: 2026-08-27 08:23:08.917031

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7a275316a0dd'
down_revision: Union[str, Sequence[str], None] = 'c3a7e9f2b5d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('agent_logs') as batch_op:
        batch_op.add_column(sa.Column('cached_tokens', sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('agent_logs') as batch_op:
        batch_op.drop_column('cached_tokens')
