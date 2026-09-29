"""add image_url to chat_messages

Revision ID: a1b2c3d4e5f6
Revises: 03d5e8a00a50
Create Date: 2026-08-30 03:50:00.000000

Persists a user-uploaded chat image (receipt/CSV attachment) to a real URL
(src/api/routes.py's upload_chat_image saves it under data/chat_uploads/{user_id}/)
so it survives a reload or switching to another session and back — before this,
the picture only ever existed as a browser-local blob: URL that vanished the moment
the tab reloaded, leaving a raw filename behind instead of the photo.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = "03d5e8a00a50"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("image_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_messages", "image_url")
