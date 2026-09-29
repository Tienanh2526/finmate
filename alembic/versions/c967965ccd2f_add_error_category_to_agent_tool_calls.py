"""add error_category to agent_tool_calls

Revision ID: c967965ccd2f
Revises: 7f896e18df51
Create Date: 2026-08-27 15:01:59.676860

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c967965ccd2f'
down_revision: Union[str, Sequence[str], None] = '7f896e18df51'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('agent_tool_calls') as batch_op:
        batch_op.add_column(sa.Column('error_category', sa.String(length=32), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('agent_tool_calls') as batch_op:
        batch_op.drop_column('error_category')
