"""add error_category to agent_logs

Revision ID: 7f896e18df51
Revises: 7a275316a0dd
Create Date: 2026-08-27 14:36:19.986345

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7f896e18df51'
down_revision: Union[str, Sequence[str], None] = '7a275316a0dd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('agent_logs') as batch_op:
        batch_op.add_column(sa.Column('error_category', sa.String(length=32), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('agent_logs') as batch_op:
        batch_op.drop_column('error_category')
