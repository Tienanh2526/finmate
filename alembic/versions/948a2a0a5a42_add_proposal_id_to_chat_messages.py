"""add proposal_id to chat_messages

Revision ID: 948a2a0a5a42
Revises: 60eb7b43a489
Create Date: 2026-08-07 10:06:18.034658

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '948a2a0a5a42'
down_revision: Union[str, Sequence[str], None] = '60eb7b43a489'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # SQLite can't ALTER a constraint onto an existing table directly — batch mode
    # rebuilds the table via copy-and-move to add the column + FK together.
    with op.batch_alter_table('chat_messages', schema=None) as batch_op:
        batch_op.add_column(sa.Column('proposal_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            'fk_chat_messages_proposal_id_audit_logs', 'audit_logs', ['proposal_id'], ['id'], ondelete='SET NULL'
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('chat_messages', schema=None) as batch_op:
        batch_op.drop_constraint('fk_chat_messages_proposal_id_audit_logs', type_='foreignkey')
        batch_op.drop_column('proposal_id')
