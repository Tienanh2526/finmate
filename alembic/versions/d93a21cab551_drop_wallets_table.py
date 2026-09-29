"""drop wallets table — wallet balance is now computed live from transactions
(sum of Transaction.amount for the user), same principle as budget.spent: a single
source of truth instead of a separate counter that has to be kept in sync by hand.

Revision ID: d93a21cab551
Revises: 976db7d709f2
Create Date: 2026-08-13 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd93a21cab551'
down_revision: Union[str, Sequence[str], None] = '976db7d709f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_index('ix_wallets_user_id', table_name='wallets')
    op.drop_table('wallets')


def downgrade() -> None:
    """Downgrade schema."""
    op.create_table(
        'wallets',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('balance', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', name='uq_wallets_user_id'),
    )
    op.create_index('ix_wallets_user_id', 'wallets', ['user_id'])
