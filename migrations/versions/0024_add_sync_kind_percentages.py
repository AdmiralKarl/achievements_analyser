"""add sync_kind percentages

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-22 20:21:10.918639

"""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0024'
down_revision: Union[str, Sequence[str], None] = '0023'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_KINDS = "'account', 'game', 'all_games'"
TARGET = (
    "(kind = 'account' AND external_id IS NOT NULL AND app_id IS NULL)"
    " OR (kind = 'game' AND app_id IS NOT NULL AND external_id IS NULL AND account_id IS NULL AND new_account_name IS NULL)"
    " OR (kind NOT IN ('account', 'game') AND external_id IS NULL AND account_id IS NULL"
    " AND new_account_name IS NULL AND app_id IS NULL)"
)


def upgrade() -> None:
    """Upgrade schema. The conditions of sync_run name only 'account' and 'game', so they hold for the new kind too."""
    op.execute("ALTER TYPE sync_kind ADD VALUE 'percentages'")


def downgrade() -> None:
    """Downgrade schema. PostgreSQL cannot drop an enum value: syncs of the percentages are deleted, the type is rebuilt."""
    op.execute("DELETE FROM sync_run WHERE kind = 'percentages'")
    # Their conditions compare kind with values of the type; they would block changing the column's type
    op.drop_index('ix_sync_run_one_active_all_games', table_name='sync_run')
    op.drop_index('ix_sync_run_one_running', table_name='sync_run')
    op.drop_constraint(op.f('ck_sync_run_target'), 'sync_run', type_='check')
    op.execute("ALTER TYPE sync_kind RENAME TO sync_kind_old")
    op.execute(f"CREATE TYPE sync_kind AS ENUM ({OLD_KINDS})")
    op.execute("ALTER TABLE sync_run ALTER COLUMN kind TYPE sync_kind USING kind::text::sync_kind")
    op.execute("DROP TYPE sync_kind_old")
    op.create_check_constraint(op.f('ck_sync_run_target'), 'sync_run', TARGET)
    op.create_index('ix_sync_run_one_running', 'sync_run', ['status'], unique=True, postgresql_where=sa.text("kind != 'game' AND status = 'running'"))
    op.create_index('ix_sync_run_one_active_all_games', 'sync_run', ['kind'], unique=True, postgresql_where=sa.text("kind NOT IN ('account', 'game') AND status IN ('waiting', 'running')"))
