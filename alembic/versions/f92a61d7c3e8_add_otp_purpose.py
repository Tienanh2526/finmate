"""add OTP challenge purpose

Revision ID: f92a61d7c3e8
Revises: e81c72a5b4f0
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f92a61d7c3e8"
down_revision: Union[str, Sequence[str], None] = "e81c72a5b4f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # On Postgres, a named Enum used in ADD COLUMN needs its type created explicitly
    # first (unlike CREATE TABLE, which does this automatically) — checkfirst=True
    # makes this a no-op on SQLite (no native enum type) and safe to re-run.
    purpose_enum = sa.Enum("registration", "password_reset", name="otppurpose")
    purpose_enum.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "otp_challenges",
        sa.Column("purpose", purpose_enum, nullable=False, server_default="registration"),
    )


def downgrade() -> None:
    op.drop_column("otp_challenges", "purpose")
    sa.Enum(name="otppurpose").drop(op.get_bind(), checkfirst=True)
