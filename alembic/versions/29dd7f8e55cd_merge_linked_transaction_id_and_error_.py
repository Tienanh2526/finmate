"""merge linked_transaction_id and error_category heads

Revision ID: 29dd7f8e55cd
Revises: e4f7a1c9d283, c967965ccd2f
Create Date: 2026-08-27 22:05:22.230301

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '29dd7f8e55cd'
down_revision: Union[str, Sequence[str], None] = ('e4f7a1c9d283', 'c967965ccd2f')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
