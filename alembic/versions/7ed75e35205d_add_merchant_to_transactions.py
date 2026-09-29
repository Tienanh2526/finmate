"""add merchant to transactions

Revision ID: 7ed75e35205d
Revises: db78e4703c55
Create Date: 2026-08-20 20:47:03.335816

Clean merchant/payee name extracted by the same AI call that already suggests
a category (src/services/categorization.py) — see src/db/models.py Transaction
for why this piggybacks on the existing classifier instead of a separate call.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '7ed75e35205d'
down_revision: Union[str, Sequence[str], None] = 'db78e4703c55'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("transactions", sa.Column("merchant", sa.String(length=120), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("transactions", "merchant")
