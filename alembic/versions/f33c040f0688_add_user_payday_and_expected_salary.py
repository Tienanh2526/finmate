"""add user payday and expected salary

Revision ID: f33c040f0688
Revises: b7e2c1d4f890
Create Date: 2026-08-18 08:27:09.873270

User-declared payday (day-of-month) and expected salary — takes priority over the
dashboard's detected/estimated payday guess (see src/db/models.py User docstring).
Both nullable; most users won't set them and the dashboard falls back to its existing
detection/estimation.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f33c040f0688'
down_revision: Union[str, Sequence[str], None] = 'b7e2c1d4f890'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("payday_day_of_month", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("expected_salary_amount", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "expected_salary_amount")
    op.drop_column("users", "payday_day_of_month")
