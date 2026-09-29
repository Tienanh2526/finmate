"""merge v0 cash-account and google-otp trigger-fix heads

Revision ID: e60b6b8a1dfe
Revises: d7ffdec46035, 1a7dc648120e
Create Date: 2026-08-24 15:29:09.288932

Two independent fixes for the same audit_logs-append-only-trigger bug landed on
different branches from the same parent (e2a7c4d9f1b3): d7ffdec46035 (this branch)
and 1a7dc648120e (anh/google-phone-otp). Alembic applies both parents' upgrade()
before this one runs, but their relative order isn't something to rely on — both are
`CREATE OR REPLACE FUNCTION`, so whichever ran second would otherwise "win" by
accident. 1a7dc648120e's version is strictly the better one (column-by-column
invariance check + restricted to source='ai_agent' rows, vs. this branch's looser
approval-transition-only check), so re-apply it explicitly here to guarantee it's
the one actually in effect after this merge, regardless of parent ordering.
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e60b6b8a1dfe'
down_revision: Union[str, Sequence[str], None] = ('d7ffdec46035', '1a7dc648120e')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_WINNING_FUNCTION_SQL = """
    CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
    RETURNS trigger AS $$
    BEGIN
        IF pg_trigger_depth() > 1 AND TG_OP = 'UPDATE' THEN
            RETURN NEW;
        END IF;

        IF TG_OP = 'UPDATE'
           AND OLD.source = 'ai_agent'
           AND OLD.approval = 'pending'
           AND NEW.approval IN ('approved', 'rejected')
           AND NEW.id = OLD.id
           AND NEW.user_id IS NOT DISTINCT FROM OLD.user_id
           AND NEW.actor_user_id IS NOT DISTINCT FROM OLD.actor_user_id
           AND NEW.action = OLD.action
           AND NEW.old_value IS NOT DISTINCT FROM OLD.old_value
           AND NEW.new_value IS NOT DISTINCT FROM OLD.new_value
           AND NEW.source = OLD.source
           AND NEW.action_payload IS NOT DISTINCT FROM OLD.action_payload
           AND NEW.review_notes IS NOT DISTINCT FROM OLD.review_notes
           AND NEW.created_at = OLD.created_at
        THEN
            RETURN NEW;
        END IF;

        RAISE EXCEPTION 'audit_logs is append-only';
    END;
    $$ LANGUAGE plpgsql
"""

_PRIOR_FUNCTION_SQL = """
    CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
    RETURNS trigger AS $$
    BEGIN
        IF pg_trigger_depth() > 1 AND TG_OP = 'UPDATE' THEN
            RETURN NEW;
        END IF;
        IF TG_OP = 'UPDATE' AND OLD.approval = 'pending' AND NEW.approval <> 'pending' THEN
            RETURN NEW;
        END IF;
        RAISE EXCEPTION 'audit_logs is append-only';
    END;
    $$ LANGUAGE plpgsql
"""


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(_WINNING_FUNCTION_SQL)


def downgrade() -> None:
    # Restores this branch's own (looser) version — matches d7ffdec46035's downgrade
    # target. 1a7dc648120e's downgrade would restore the pre-fix, always-blocking
    # version; picking the less-broken of the two on a downgrade seems safer than
    # regressing all the way back to "every approve/reject 500s".
    if op.get_bind().dialect.name == "postgresql":
        op.execute(_PRIOR_FUNCTION_SQL)
