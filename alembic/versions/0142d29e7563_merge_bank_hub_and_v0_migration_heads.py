"""merge bank hub and v0 migration heads

Revision ID: 0142d29e7563
Revises: 78f573238c53, a9c4e1f7b2d8
Create Date: 2026-08-19 10:01:38.213817

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0142d29e7563'
down_revision: Union[str, Sequence[str], None] = ('78f573238c53', 'a9c4e1f7b2d8')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
