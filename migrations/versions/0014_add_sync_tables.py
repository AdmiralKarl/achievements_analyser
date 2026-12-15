"""add sync tables

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-09 16:34:41.928450

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0014'
down_revision: Union[str, Sequence[str], None] = '0013'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('sync_run',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Enum('account', 'game', name='sync_kind'), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=True),
    sa.Column('external_id', sa.String(), nullable=True),
    sa.Column('new_account_name', sa.String(), nullable=True),
    sa.Column('app_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.Enum('waiting', 'running', 'finished', 'failed', 'aborted', name='sync_status'), nullable=False),
    sa.Column('trigger', sa.Enum('manual', 'schedule', name='sync_trigger'), nullable=False),
    sa.Column('requested_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('planned', sa.Integer(), server_default='0', nullable=False),
    sa.Column('done', sa.Integer(), server_default='0', nullable=False),
    sa.Column('imported', sa.Integer(), server_default='0', nullable=False),
    sa.Column('updated', sa.Integer(), server_default='0', nullable=False),
    sa.Column('linked', sa.Integer(), server_default='0', nullable=False),
    sa.Column('skipped', sa.Integer(), server_default='0', nullable=False),
    sa.Column('hidden', sa.Integer(), server_default='0', nullable=False),
    sa.Column('failed', sa.Integer(), server_default='0', nullable=False),
    sa.Column('error', sa.String(), nullable=True),
    sa.Column('celery_id', sa.String(), nullable=True),
    sa.CheckConstraint("(kind = 'account' AND external_id IS NOT NULL AND app_id IS NULL) OR (kind = 'game' AND app_id IS NOT NULL AND external_id IS NULL AND account_id IS NULL AND new_account_name IS NULL)", name=op.f('ck_sync_run_target')),
    sa.ForeignKeyConstraint(['account_id'], ['player_account.id'], name=op.f('fk_sync_run_account_id_player_account'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['requested_by'], ['web_user.id'], name=op.f('fk_sync_run_requested_by_web_user'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sync_run'))
    )
    op.create_index(op.f('ix_sync_run_account_id'), 'sync_run', ['account_id'], unique=False)
    op.create_index('ix_sync_run_one_active_per_account', 'sync_run', ['external_id'], unique=True, postgresql_where=sa.text("status IN ('waiting', 'running')"))
    op.create_index('ix_sync_run_one_running', 'sync_run', ['kind'], unique=True, postgresql_where=sa.text("kind = 'account' AND status = 'running'"))
    op.create_table('sync_failed_game',
    sa.Column('sync_id', sa.Integer(), nullable=False),
    sa.Column('app_id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('reason', sa.String(), nullable=False),
    sa.ForeignKeyConstraint(['sync_id'], ['sync_run.id'], name=op.f('fk_sync_failed_game_sync_id_sync_run'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('sync_id', 'app_id', name=op.f('pk_sync_failed_game'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('sync_failed_game')
    op.drop_index('ix_sync_run_one_running', table_name='sync_run', postgresql_where=sa.text("kind = 'account' AND status = 'running'"))
    op.drop_index('ix_sync_run_one_active_per_account', table_name='sync_run', postgresql_where=sa.text("status IN ('waiting', 'running')"))
    op.drop_index(op.f('ix_sync_run_account_id'), table_name='sync_run')
    op.drop_table('sync_run')
    # create_table created the enum types, but drop_table does not drop them
    op.execute("DROP TYPE sync_trigger")
    op.execute("DROP TYPE sync_status")
    op.execute("DROP TYPE sync_kind")
