"""add payday_spending_spike and small_purchase_streak notification types

Revision ID: f1a2b3c4d5e6
Revises: d93a21cab551
Create Date: 2026-08-13 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1a2b3c4d5e6'
down_revision: Union[str, Sequence[str], None] = 'd93a21cab551'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD_TYPES = ('budget_warning', 'budget_exceeded', 'goal_milestone', 'goal_completed', 'spending_pattern_alert')
_NEW_TYPES = (*_OLD_TYPES, 'payday_spending_spike', 'small_purchase_streak')


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        # Postgres native enums aren't swapped via ALTER COLUMN TYPE like SQLite's
        # CHECK-constraint-backed enum — new values are added to the type in place.
        # Each ADD VALUE needs its own statement (can't add multiple in one call).
        op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'payday_spending_spike'")
        op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'small_purchase_streak'")
    else:
        with op.batch_alter_table('notifications') as batch_op:
            batch_op.alter_column(
                'type',
                existing_type=sa.Enum(*_OLD_TYPES, name='notificationtype'),
                type_=sa.Enum(*_NEW_TYPES, name='notificationtype'),
                existing_nullable=False,
            )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        # Postgres has no DROP VALUE — rebuild the type under the same name with the
        # reduced value set: rename the current type out of the way, create a fresh
        # one with the old values, recast the column, then drop the renamed original.
        op.execute("ALTER TYPE notificationtype RENAME TO notificationtype_old")
        sa.Enum(*_OLD_TYPES, name='notificationtype').create(bind, checkfirst=False)
        op.execute(
            "ALTER TABLE notifications ALTER COLUMN type TYPE notificationtype "
            "USING type::text::notificationtype"
        )
        op.execute("DROP TYPE notificationtype_old")
    else:
        with op.batch_alter_table('notifications') as batch_op:
            batch_op.alter_column(
                'type',
                existing_type=sa.Enum(*_NEW_TYPES, name='notificationtype'),
                type_=sa.Enum(*_OLD_TYPES, name='notificationtype'),
                existing_nullable=False,
            )
