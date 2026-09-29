"""fix audit log append only trigger to allow proposal resolution

Revision ID: d7ffdec46035
Revises: af45c7e93323
Create Date: 2026-08-24 14:28:06.339531

b7e2c1d4f890 added a Postgres trigger making `audit_logs` append-only — but the
SAME table is also where every HITL proposal lives (AuditLog rows with
approval='pending' created by propose_create_transaction/propose_budget_update/
etc.), and approving/rejecting one is a plain `UPDATE audit_logs SET
approval=..., result=... WHERE id=...` (src/api/proposals.py). The original
trigger body only exempted nested-trigger UPDATEs (a cascading FK SET NULL), not
this direct top-level one, so on real Postgres every single proposal approval/
rejection raised "audit_logs is append-only" and 500'd — the entire HITL
approve/reject flow was broken (undetected until now: pytest runs against
SQLite, which never runs Postgres triggers, and this hadn't been exercised
against a real local/prod Postgres since the trigger migration was added).

Fix: also exempt the one legitimate mutation — resolving a still-pending row
(approval: pending -> approved/rejected). Once a row leaves pending it can never
be changed again, so this doesn't weaken the original "audit trail can't be
tampered with after the fact" guarantee; it just allows the one state
transition the app's own pending-proposal design depends on.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'd7ffdec46035'
down_revision: Union[str, Sequence[str], None] = 'af45c7e93323'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
            CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
            RETURNS trigger AS $$
            BEGIN
                -- Allow PostgreSQL's own FK action to anonymize a deleted user by
                -- setting actor/subject ids to NULL; direct app UPDATE/DELETE remains blocked.
                IF pg_trigger_depth() > 1 AND TG_OP = 'UPDATE' THEN
                    RETURN NEW;
                END IF;
                -- Allow resolving a pending HITL proposal (pending -> approved/rejected).
                -- Once a row leaves 'pending' this no longer applies, so it can never be
                -- changed again — the append-only guarantee holds for every row's final state.
                IF TG_OP = 'UPDATE' AND OLD.approval = 'pending' AND NEW.approval <> 'pending' THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION 'audit_logs is append-only';
            END;
            $$ LANGUAGE plpgsql
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
            CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
            RETURNS trigger AS $$
            BEGIN
                IF pg_trigger_depth() > 1 AND TG_OP = 'UPDATE' THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION 'audit_logs is append-only';
            END;
            $$ LANGUAGE plpgsql
        """)
