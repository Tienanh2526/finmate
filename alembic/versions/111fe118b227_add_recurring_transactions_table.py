"""add recurring_transactions table

Revision ID: 111fe118b227
Revises: d68497bd6b4d
Create Date: 2026-08-12 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '111fe118b227'
down_revision: Union[str, Sequence[str], None] = 'd68497bd6b4d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'recurring_transactions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('normalized_key', sa.String(length=300), nullable=False),
        sa.Column('description', sa.String(length=500), nullable=False),
        sa.Column('category_id', sa.Integer(), sa.ForeignKey('categories.id', ondelete='SET NULL'), nullable=True),
        sa.Column('type', sa.Enum('chi', 'thu', name='txtype'), nullable=False),
        sa.Column('amount', sa.Integer(), nullable=False),
        sa.Column('frequency', sa.Enum('monthly', 'quarterly', 'yearly', name='recurringfrequency'), nullable=False),
        sa.Column('occurrence_count', sa.Integer(), nullable=False),
        sa.Column('last_transaction_date', sa.Date(), nullable=False),
        sa.Column('next_expected_date', sa.Date(), nullable=False),
        sa.Column(
            'status',
            sa.Enum('pending_confirmation', 'confirmed', 'dismissed', name='recurringstatus'),
            nullable=False,
            server_default='pending_confirmation',
        ),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', 'normalized_key', name='uq_recurring_user_key'),
    )
    op.create_index('ix_recurring_transactions_user_id', 'recurring_transactions', ['user_id'])
    op.create_index('ix_recurring_transactions_created_at', 'recurring_transactions', ['created_at'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_recurring_transactions_created_at', table_name='recurring_transactions')
    op.drop_index('ix_recurring_transactions_user_id', table_name='recurring_transactions')
    op.drop_table('recurring_transactions')
