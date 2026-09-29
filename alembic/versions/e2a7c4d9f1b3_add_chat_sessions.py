"""add chat sessions

Revision ID: e2a7c4d9f1b3
Revises: c7d9e3f1a5b8
Create Date: 2026-08-23 17:00:00.000000

Introduces `chat_sessions` so a user can have multiple separate conversation
threads ("Lịch sử hoạt động") instead of one continuous thread per user.
Backfills one session per user with existing `chat_messages` (titled from
their first message) before making `chat_messages.session_id` NOT NULL, so no
historical message is orphaned.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e2a7c4d9f1b3"
down_revision: Union[str, Sequence[str], None] = "c7d9e3f1a5b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _chat_messages_table() -> sa.Table:
    return sa.table(
        "chat_messages",
        sa.column("id", sa.Integer()),
        sa.column("user_id", sa.Integer()),
        sa.column("session_id", sa.Integer()),
        sa.column("role", sa.Enum("user", "ai", name="chatrole")),
        sa.column("content", sa.Text()),
        sa.column("created_at", sa.DateTime()),
    )


def _chat_sessions_table() -> sa.Table:
    return sa.table(
        "chat_sessions",
        sa.column("id", sa.Integer()),
        sa.column("user_id", sa.Integer()),
        sa.column("title", sa.String(120)),
        sa.column("created_at", sa.DateTime()),
        sa.column("updated_at", sa.DateTime()),
    )


def upgrade() -> None:
    op.create_table(
        "chat_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chat_sessions_user_id", "chat_sessions", ["user_id"])
    op.create_index("ix_chat_sessions_updated_at", "chat_sessions", ["updated_at"])

    op.add_column("chat_messages", sa.Column("session_id", sa.Integer(), nullable=True))

    connection = op.get_bind()
    messages = _chat_messages_table()
    sessions = _chat_sessions_table()

    user_ids = connection.execute(
        sa.select(messages.c.user_id).distinct().where(messages.c.session_id.is_(None))
    ).scalars().all()

    for user_id in user_ids:
        first_user_message = connection.execute(
            sa.select(messages.c.content)
            .where(messages.c.user_id == user_id, messages.c.role == "user")
            .order_by(messages.c.created_at, messages.c.id)
            .limit(1)
        ).scalar()
        title = (first_user_message or "Cuộc trò chuyện cũ")[:120]

        bounds = connection.execute(
            sa.select(sa.func.min(messages.c.created_at), sa.func.max(messages.c.created_at))
            .where(messages.c.user_id == user_id)
        ).one()

        new_session_id = connection.execute(
            sessions.insert()
            .values(user_id=user_id, title=title, created_at=bounds[0], updated_at=bounds[1])
            .returning(sessions.c.id)
        ).scalar()

        op.execute(
            messages.update()
            .where(messages.c.user_id == user_id, messages.c.session_id.is_(None))
            .values(session_id=new_session_id)
        )

    op.alter_column("chat_messages", "session_id", nullable=False)
    op.create_index("ix_chat_messages_session_id", "chat_messages", ["session_id"])
    op.create_foreign_key(
        "fk_chat_messages_session_id_chat_sessions",
        "chat_messages", "chat_sessions", ["session_id"], ["id"], ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_chat_messages_session_id_chat_sessions", "chat_messages", type_="foreignkey")
    op.drop_index("ix_chat_messages_session_id", table_name="chat_messages")
    op.drop_column("chat_messages", "session_id")
    op.drop_index("ix_chat_sessions_updated_at", table_name="chat_sessions")
    op.drop_index("ix_chat_sessions_user_id", table_name="chat_sessions")
    op.drop_table("chat_sessions")
