"""merge overall budgets and avatar url

Revision ID: f32c5dbda57a
Revises: a1c2f6b9d3e7, a41e2c7d9b10
Create Date: 2026-08-11 08:50:25.409720

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f32c5dbda57a'
down_revision: Union[str, Sequence[str], None] = ('a1c2f6b9d3e7', 'a41e2c7d9b10')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
