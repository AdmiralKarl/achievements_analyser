"""add dates of achievement updates

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-23 15:13:55.548149

"""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0025'
down_revision: Union[str, Sequence[str], None] = '0024'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('achievement_update',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('app_id', sa.Integer(), nullable=False),
    sa.Column('available_since', sa.Date(), nullable=False),
    sa.Column('name', sa.String(), nullable=True),
    sa.Column('source', sa.String(), nullable=True),
    sa.Column('entered_by', sa.Integer(), nullable=True),
    sa.Column('entered_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['app_id'], ['game.app_id'], name=op.f('fk_achievement_update_app_id_game'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['entered_by'], ['web_user.id'], name=op.f('fk_achievement_update_entered_by_web_user'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_achievement_update')),
    sa.UniqueConstraint('app_id', 'id', name=op.f('uq_achievement_update_app_id'))
    )
    op.create_table('achievement_available_since',
    sa.Column('app_id', sa.Integer(), nullable=False),
    sa.Column('api_name', sa.String(), nullable=False),
    sa.Column('update_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['app_id', 'api_name'], ['achievement.app_id', 'achievement.api_name'], name=op.f('fk_achievement_available_since_app_id_achievement'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['app_id', 'update_id'], ['achievement_update.app_id', 'achievement_update.id'], name=op.f('fk_achievement_available_since_app_id_achievement_update'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('app_id', 'api_name', name=op.f('pk_achievement_available_since'))
    )
    op.add_column('achievement_set', sa.Column('dlc_release_date', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('achievement_set', 'dlc_release_date')
    op.drop_table('achievement_available_since')
    op.drop_table('achievement_update')
