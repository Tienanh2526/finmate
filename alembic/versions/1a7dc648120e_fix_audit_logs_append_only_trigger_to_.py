"""fix audit_logs append-only trigger to allow HITL proposal resolution

Revision ID: 1a7dc648120e
Revises: e2a7c4d9f1b3
Create Date: 2026-08-24 09:42:17.686246

"""
from collections.abc import Sequence

from alembic import op

revision: str = "1a7dc648120e"
down_revision: str | Sequence[str] | None = "e2a7c4d9f1b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# b7e2c1d4f890 made audit_logs append-only at the DB level with no carve-out for the
# one legitimate mutation the app performs: /proposals/{id}/approve|reject flipping a
# still-pending HITL proposal's approval/result columns (propose_budget_update and
# friends insert that row as approval=pending; the approve/reject endpoints UPDATE it
# in place, they never insert a new row). The old trigger only exempted nested-trigger
# updates (pg_trigger_depth() > 1, for the FK ON DELETE SET NULL anonymization path),
# so every direct top-level UPDATE — i.e. every real approve/reject call — hit
# `RAISE EXCEPTION 'audit_logs is append-only'` and surfaced to the user as a 500.
# Invisible in the test suite: it only runs on the `postgresql` dialect and the test
# suite always uses SQLite, so all 20+ proposal approve/reject tests stayed green
# while the trigger silently broke the feature everywhere it actually runs.
_FUNCTION_SQL = """
    CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
    RETURNS trigger AS $$
    BEGIN
        -- Allow PostgreSQL's own FK action to anonymize a deleted user by
        -- setting actor/subject ids to NULL; direct app UPDATE/DELETE remains blocked.
        IF pg_trigger_depth() > 1 AND TG_OP = 'UPDATE' THEN
            RETURN NEW;
        END IF;

        -- Allow exactly the HITL resolution transition: a still-pending AI-proposed
        -- row flipping to approved/rejected via approval + result, with every other
        -- column — including the row identity and its action_payload — unchanged.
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
        RAISE EXCEPTION 'audit_logs is append-only';
    END;
    $$ LANGUAGE plpgsql
"""


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(_FUNCTION_SQL)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(_PRIOR_FUNCTION_SQL)
