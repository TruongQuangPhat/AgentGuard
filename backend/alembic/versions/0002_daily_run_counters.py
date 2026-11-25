"""daily run counters for GLOBAL_DAILY_RUN_CAP (D108)

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-24 22:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "daily_run_counters",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("runs", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("runs >= 0", name=op.f("ck_daily_run_counters_runs_non_negative")),
        sa.PrimaryKeyConstraint("day", name=op.f("pk_daily_run_counters")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("daily_run_counters")
