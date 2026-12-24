"""add achievement_percent_history

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-22 18:56:59.366239

"""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0023'
down_revision: Union[str, Sequence[str], None] = '0022'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('achievement_percent_history',
    sa.Column('app_id', sa.Integer(), nullable=False),
    sa.Column('api_name', sa.String(), nullable=False),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('set_id', sa.Integer(), nullable=False),
    sa.Column('percent_tenths', sa.SmallInteger(), nullable=False),
    sa.ForeignKeyConstraint(['app_id', 'api_name'], ['achievement.app_id', 'achievement.api_name'], name=op.f('fk_achievement_percent_history_app_id_achievement'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('app_id', 'api_name', 'first_seen_at', name=op.f('pk_achievement_percent_history'))
    )
    op.add_column('game', sa.Column('percentages_checked_at', sa.DateTime(timezone=True), nullable=True))

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON achievement_percent_history TO app_worker")

    # The history starts with the stored percentages; every import so far wrote them together with last_fetched_at.
    # Archived achievements are left out: Steam may no longer send them, so their value can be older.
    op.execute(
        "INSERT INTO achievement_percent_history (app_id, api_name, first_seen_at, last_seen_at, set_id, percent_tenths) "
        "SELECT a.app_id, a.api_name, g.last_fetched_at, g.last_fetched_at, a.set_id, round(a.global_percent * 10)::smallint "
        "FROM achievement a JOIN game g ON g.app_id = a.app_id "
        "WHERE NOT a.archived"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('game', 'percentages_checked_at')
    op.drop_table('achievement_percent_history')
