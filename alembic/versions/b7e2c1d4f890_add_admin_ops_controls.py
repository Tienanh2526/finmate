"""add admin RBAC, trace versions, and audit actor metadata

Revision ID: b7e2c1d4f890
Revises: 9d4653186648
Create Date: 2026-08-17 18:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b7e2c1d4f890"
down_revision: str | Sequence[str] | None = "9d4653186648"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("admin_role", sa.String(length=20), nullable=True))

    with op.batch_alter_table("agent_logs") as batch_op:
        batch_op.add_column(sa.Column("prompt_version", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("agent_version", sa.String(length=64), nullable=True))

    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.add_column(sa.Column("actor_user_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("review_notes", sa.String(length=500), nullable=True))
        batch_op.create_foreign_key(
            "fk_audit_logs_actor_user_id_users",
            "users",
            ["actor_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_audit_logs_actor_user_id", ["actor_user_id"])

    # Preserve access for existing admin accounts while making the permission explicit.
    op.execute("UPDATE users SET admin_role = 'super_admin' WHERE role = 'admin' AND admin_role IS NULL")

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
                RAISE EXCEPTION 'audit_logs is append-only';
            END;
            $$ LANGUAGE plpgsql
        """)
        op.execute("""
            CREATE TRIGGER audit_logs_append_only
            BEFORE UPDATE OR DELETE ON audit_logs
            FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation()
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs")
        op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_mutation()")

    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.drop_index("ix_audit_logs_actor_user_id")
        batch_op.drop_constraint("fk_audit_logs_actor_user_id_users", type_="foreignkey")
        batch_op.drop_column("review_notes")
        batch_op.drop_column("actor_user_id")

    with op.batch_alter_table("agent_logs") as batch_op:
        batch_op.drop_column("agent_version")
        batch_op.drop_column("prompt_version")

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("admin_role")
