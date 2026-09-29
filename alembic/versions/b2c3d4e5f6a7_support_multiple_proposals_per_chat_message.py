"""support multiple proposals per chat message

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-08-30 06:00:00.000000

Real bug reported by a user: describing several expenses in one message ("60k tiền
xăng, 30k tiền trà chanh, 3k tiền gửi xe") makes the agent call propose_create_transaction
once per expense, creating 3 pending AuditLog proposals — but chat_messages.proposal_id
was a single nullable FK, so src/api/routes.py could only ever attach the FIRST one to
the AI's reply. The other 2 proposals were created successfully (still sitting in
audit_logs as pending) but had no "Xem đề xuất" button anywhere in the chat UI to act on
them, leaving them stuck pending forever from the user's point of view.

Replaces the single proposal_id FK with proposal_ids_json (a JSON array of AuditLog
ids), matching the pattern already used for citations_json/widget_json on this same
table. Existing single ids are backfilled into a one-element array; nothing is dropped.
"""
import json
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b2c3d4e5f6a7"
down_revision: str | Sequence[str] | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_chat_messages = sa.table(
    "chat_messages",
    sa.column("id", sa.Integer),
    sa.column("proposal_id", sa.Integer),
    sa.column("proposal_ids_json", sa.Text),
)


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("proposal_ids_json", sa.Text(), nullable=True))

    conn = op.get_bind()
    rows = conn.execute(
        sa.select(_chat_messages.c.id, _chat_messages.c.proposal_id).where(_chat_messages.c.proposal_id.isnot(None))
    ).fetchall()
    for row in rows:
        conn.execute(
            _chat_messages.update()
            .where(_chat_messages.c.id == row.id)
            .values(proposal_ids_json=json.dumps([row.proposal_id]))
        )

    op.drop_column("chat_messages", "proposal_id")


def downgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column("proposal_id", sa.Integer(), sa.ForeignKey("audit_logs.id", ondelete="SET NULL"), nullable=True),
    )

    conn = op.get_bind()
    rows = conn.execute(
        sa.select(_chat_messages.c.id, _chat_messages.c.proposal_ids_json).where(
            _chat_messages.c.proposal_ids_json.isnot(None)
        )
    ).fetchall()
    for row in rows:
        ids = json.loads(row.proposal_ids_json)
        if ids:
            # Lossy: a message that gained several proposals under proposal_ids_json can
            # only carry one back into the single FK column — keeps the first, same as
            # the original bug this migration fixes.
            conn.execute(_chat_messages.update().where(_chat_messages.c.id == row.id).values(proposal_id=ids[0]))

    op.drop_column("chat_messages", "proposal_ids_json")
