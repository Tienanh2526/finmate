"""add pending password to OTP challenges

Revision ID: d6f3a2c91470
Revises: b25f5c9a1d02
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d6f3a2c91470"
down_revision: Union[str, Sequence[str], None] = "b25f5c9a1d02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("otp_challenges", sa.Column("pending_password_hash", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("otp_challenges", "pending_password_hash")
