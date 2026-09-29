"""add linked_transaction_id to transactions

Revision ID: e4f7a1c9d283
Revises: c3a7e9f2b5d6
Create Date: 2026-08-27 18:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e4f7a1c9d283'
down_revision: Union[str, Sequence[str], None] = 'c3a7e9f2b5d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('transactions') as batch_op:
        batch_op.add_column(sa.Column('linked_transaction_id', sa.Integer(), nullable=True))
        batch_op.create_index(
            'ix_transactions_linked_transaction_id', ['linked_transaction_id'], unique=False
        )
        batch_op.create_foreign_key(
            'fk_transactions_linked_transaction_id_transactions',
            'transactions', ['linked_transaction_id'], ['id'], ondelete='SET NULL',
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('transactions') as batch_op:
        batch_op.drop_constraint('fk_transactions_linked_transaction_id_transactions', type_='foreignkey')
        batch_op.drop_index('ix_transactions_linked_transaction_id')
        batch_op.drop_column('linked_transaction_id')
