"""add wallets table

Revision ID: 976db7d709f2
Revises: 111fe118b227
Create Date: 2026-08-12 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '976db7d709f2'
down_revision: Union[str, Sequence[str], None] = '111fe118b227'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'wallets',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('balance', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', name='uq_wallets_user_id'),
    )
    op.create_index('ix_wallets_user_id', 'wallets', ['user_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_wallets_user_id', table_name='wallets')
    op.drop_table('wallets')
