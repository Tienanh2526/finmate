"""merge v0 sync (merchant detection) and prior bank-hub/v0 merge heads

Revision ID: dc12ce915fc8
Revises: 0142d29e7563, 7ed75e35205d
Create Date: 2026-08-20 23:57:14.028064

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'dc12ce915fc8'
down_revision: Union[str, Sequence[str], None] = ('0142d29e7563', '7ed75e35205d')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
