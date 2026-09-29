"""add user avatar URL

Revision ID: a41e2c7d9b10
Revises: f92a61d7c3e8
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a41e2c7d9b10"
down_revision: Union[str, Sequence[str], None] = "f92a61d7c3e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar_url", sa.String(length=2048), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "avatar_url")
