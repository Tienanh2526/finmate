"""add spending_pattern_alert notification type

Revision ID: c8e4a1f6b930
Revises: f32c5dbda57a
Create Date: 2026-08-11 09:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c8e4a1f6b930'
down_revision: Union[str, Sequence[str], None] = 'f32c5dbda57a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD_TYPES = ('budget_warning', 'budget_exceeded', 'goal_milestone', 'goal_completed')
_NEW_TYPES = (*_OLD_TYPES, 'spending_pattern_alert')


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        # Postgres native enums aren't swapped via ALTER COLUMN TYPE like SQLite's
        # CHECK-constraint-backed enum — new values are added to the type in place.
        # Can't run inside the same transaction that then uses the new value, but
        # this migration only adds it, so that's not a concern here.
        op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'spending_pattern_alert'")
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
