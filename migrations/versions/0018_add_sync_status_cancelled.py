"""add sync status cancelled

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-12 16:19:10.015876

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0018'
down_revision: Union[str, Sequence[str], None] = '0017'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_VALUES = "'waiting', 'running', 'finished', 'failed', 'aborted'"
# Their predicates compare status with values of the type; they would block changing the column's type
PARTIAL_INDEXES = {
    "ix_sync_run_one_active_per_account": ("external_id", "status IN ('waiting', 'running')"),
    "ix_sync_run_one_running": ("kind", "kind = 'account' AND status = 'running'"),
}


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE sync_status ADD VALUE 'cancelled'")


def downgrade() -> None:
    """Downgrade schema. PostgreSQL cannot drop an enum value: cancelled syncs become aborted, the type is rebuilt."""
    op.execute("UPDATE sync_run SET status = 'aborted' WHERE status = 'cancelled'")
    for name in PARTIAL_INDEXES:
        op.drop_index(name, table_name="sync_run")
    op.execute("ALTER TYPE sync_status RENAME TO sync_status_old")
    op.execute(f"CREATE TYPE sync_status AS ENUM ({OLD_VALUES})")
    op.execute("ALTER TABLE sync_run ALTER COLUMN status TYPE sync_status USING status::text::sync_status")
    op.execute("DROP TYPE sync_status_old")
    for name, (column, where) in PARTIAL_INDEXES.items():
        op.create_index(name, "sync_run", [column], unique=True, postgresql_where=sa.text(where))
