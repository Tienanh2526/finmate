"""add passwordless OTP authentication

Revision ID: b25f5c9a1d02
Revises: 948a2a0a5a42
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b25f5c9a1d02"
down_revision: Union[str, Sequence[str], None] = "948a2a0a5a42"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # On Postgres, a named Enum used in ADD COLUMN needs its type created explicitly
    # first (unlike CREATE TABLE, which does this automatically) — checkfirst=True
    # makes this a no-op on SQLite (no native enum type) and safe to re-run.
    auth_provider_enum = sa.Enum("password", "google", "phone", name="authprovider")
    auth_provider_enum.create(op.get_bind(), checkfirst=True)

    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column("email", existing_type=sa.String(255), nullable=True)
        batch_op.alter_column("password_hash", existing_type=sa.String(255), nullable=True)
        batch_op.create_index("ix_users_phone", ["phone"], unique=True)
        batch_op.add_column(sa.Column("auth_provider", auth_provider_enum, nullable=True))
        batch_op.add_column(sa.Column("provider_user_id", sa.String(255), nullable=True))
        batch_op.add_column(sa.Column("email_verified", sa.Boolean(), nullable=True))
        batch_op.add_column(sa.Column("phone_verified", sa.Boolean(), nullable=True))
        batch_op.create_unique_constraint("uq_users_provider_user_id", ["provider_user_id"])

    # Postgres has a real boolean column type and rejects bare 0/1 literals for it
    # (SQLite treats booleans as integers and accepts either form) — true/false works
    # on both.
    op.execute("UPDATE users SET auth_provider = 'password', email_verified = false, phone_verified = false")
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column("auth_provider", existing_type=auth_provider_enum, nullable=False)
        batch_op.alter_column("email_verified", existing_type=sa.Boolean(), nullable=False)
        batch_op.alter_column("phone_verified", existing_type=sa.Boolean(), nullable=False)

    op.create_table(
        "otp_challenges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("channel", sa.Enum("email", "sms", name="otpchannel"), nullable=False),
        sa.Column("destination", sa.String(255), nullable=False),
        sa.Column("code_hash", sa.String(255), nullable=False),
        sa.Column("pending_name", sa.String(255), nullable=False),
        sa.Column("provider_user_id", sa.String(255), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_otp_challenges_destination", "otp_challenges", ["destination"])
    op.create_index("ix_otp_challenges_created_at", "otp_challenges", ["created_at"])


def downgrade() -> None:
    op.drop_table("otp_challenges")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint("uq_users_provider_user_id", type_="unique")
        batch_op.drop_column("phone_verified")
        batch_op.drop_column("email_verified")
        batch_op.drop_column("provider_user_id")
        batch_op.drop_column("auth_provider")
        batch_op.drop_index("ix_users_phone")
        batch_op.alter_column("password_hash", existing_type=sa.String(255), nullable=False)
        batch_op.alter_column("email", existing_type=sa.String(255), nullable=False)

    sa.Enum(name="authprovider").drop(op.get_bind(), checkfirst=True)
