"""add bcu fields to gerchik_levels

Revision ID: 49f10729908a
Revises: 8e78e9c767fc
Create Date: 2026-...
"""

from alembic import op
import sqlalchemy as sa

revision = "49f10729908a"
down_revision = "be9cda967a17"  # = create candles_agg table (бывшая голова ветки)
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("gerchik_levels", sa.Column("bcu_bar_index", sa.Integer(), nullable=True))
    op.add_column("gerchik_levels", sa.Column("bcu_datetime", sa.DateTime(), nullable=True))
    op.add_column("gerchik_levels", sa.Column("bcu_range", sa.Numeric(12, 4), nullable=True))


def downgrade() -> None:
    op.drop_column("gerchik_levels", "bcu_range")
    op.drop_column("gerchik_levels", "bcu_datetime")
    op.drop_column("gerchik_levels", "bcu_bar_index")
