"""init: create achievement tables

Revision ID: 0001
Revises: 
Create Date: 2026-11-20 20:50:06.220264

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Values are written out on purpose instead of importing the Language / AppType enums: a migration must
# keep describing the schema of its point in time, even after an enum gets new members.
# create_type=False: each type is created once below, not once per table that uses it.
LANGUAGE = postgresql.ENUM("english", "german", name="language", create_type=False)
# Only kinds of apps that can have achievements (see AppType)
APP_TYPE_VALUES = ("game", "demo", "mod", "software", "beta")
APP_TYPE = postgresql.ENUM(*APP_TYPE_VALUES, name="app_type", create_type=False)
PLATFORM = postgresql.ENUM("steam", name="platform", create_type=False)


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE TYPE language AS ENUM ('english', 'german')")
    op.execute(f"CREATE TYPE app_type AS ENUM ({', '.join(repr(value) for value in APP_TYPE_VALUES)})")
    op.execute("CREATE TYPE platform AS ENUM ('steam')")
    op.create_table('game',
    sa.Column('app_id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('app_type', APP_TYPE, nullable=False),
    sa.Column('release_date', sa.DateTime(timezone=True), nullable=True),
    sa.Column('original_release_date', sa.DateTime(timezone=True), nullable=True),
    sa.Column('is_early_access', sa.Boolean(), nullable=False),
    sa.Column('schema_version', sa.Integer(), nullable=False),
    sa.Column('schema_hash', sa.BigInteger(), nullable=False),
    sa.Column('last_fetched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('app_id', name=op.f('pk_game'))
    )
    op.create_table('game_translation',
    sa.Column('app_id', sa.Integer(), nullable=False),
    sa.Column('language', LANGUAGE, nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('short_description', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['app_id'], ['game.app_id'], name=op.f('fk_game_translation_app_id_game'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('app_id', 'language', name=op.f('pk_game_translation'))
    )
    op.create_table('achievement_set',
    sa.Column('app_id', sa.Integer(), nullable=False),
    sa.Column('set_id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('dlc_app_id', sa.Integer(), nullable=True),
    sa.Column('archived', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['app_id'], ['game.app_id'], name=op.f('fk_achievement_set_app_id_game'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('app_id', 'set_id', name=op.f('pk_achievement_set'))
    )
    op.create_table('achievement',
    sa.Column('app_id', sa.Integer(), nullable=False),
    sa.Column('api_name', sa.String(), nullable=False),
    sa.Column('set_id', sa.Integer(), nullable=False),
    sa.Column('hidden', sa.Boolean(), nullable=False),
    sa.Column('archived', sa.Boolean(), nullable=False),
    sa.Column('icon_url', sa.String(), nullable=False),
    sa.Column('icon_gray_url', sa.String(), nullable=False),
    sa.Column('global_percent', sa.Double(), nullable=False),
    sa.ForeignKeyConstraint(['app_id', 'set_id'], ['achievement_set.app_id', 'achievement_set.set_id'], name=op.f('fk_achievement_app_id_achievement_set'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('app_id', 'api_name', name=op.f('pk_achievement'))
    )
    op.create_table('achievement_set_translation',
    sa.Column('app_id', sa.Integer(), nullable=False),
    sa.Column('set_id', sa.Integer(), nullable=False),
    sa.Column('language', LANGUAGE, nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.ForeignKeyConstraint(['app_id', 'set_id'], ['achievement_set.app_id', 'achievement_set.set_id'], name=op.f('fk_achievement_set_translation_app_id_achievement_set'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('app_id', 'set_id', 'language', name=op.f('pk_achievement_set_translation'))
    )
    op.create_table('achievement_translation',
    sa.Column('app_id', sa.Integer(), nullable=False),
    sa.Column('api_name', sa.String(), nullable=False),
    sa.Column('language', LANGUAGE, nullable=False),
    sa.Column('display_name', sa.String(), nullable=False),
    sa.Column('description', sa.String(), nullable=False),
    sa.ForeignKeyConstraint(['app_id', 'api_name'], ['achievement.app_id', 'achievement.api_name'], name=op.f('fk_achievement_translation_app_id_achievement'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('app_id', 'api_name', 'language', name=op.f('pk_achievement_translation'))
    )

    op.create_table('player_account',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('platform', PLATFORM, nullable=False),
    sa.Column('external_id', sa.String(), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('display_name', sa.String(), nullable=False),
    sa.Column('is_public', sa.Boolean(), nullable=False),
    sa.Column('last_logoff', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_fetched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_player_account')),
    sa.UniqueConstraint('platform', 'external_id', name=op.f('uq_player_account_platform'))
    )
    op.create_table('owned_game',
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('app_id', sa.Integer(), nullable=False),
    sa.Column('playtime_minutes', sa.Integer(), nullable=False),
    sa.Column('achievements_playtime', sa.Integer(), nullable=True),
    sa.Column('achievements_fetched_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['account_id'], ['player_account.id'], name=op.f('fk_owned_game_account_id_player_account'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['app_id'], ['game.app_id'], name=op.f('fk_owned_game_app_id_game'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('account_id', 'app_id', name=op.f('pk_owned_game'))
    )
    op.create_table('unlocked_achievement',
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('app_id', sa.Integer(), nullable=False),
    sa.Column('api_name', sa.String(), nullable=False),
    sa.Column('unlocked_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['account_id', 'app_id'], ['owned_game.account_id', 'owned_game.app_id'], name=op.f('fk_unlocked_achievement_account_id_owned_game'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['app_id', 'api_name'], ['achievement.app_id', 'achievement.api_name'], name=op.f('fk_unlocked_achievement_app_id_achievement'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('account_id', 'app_id', 'api_name', name=op.f('pk_unlocked_achievement'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('unlocked_achievement')
    op.drop_table('owned_game')
    op.drop_table('player_account')
    op.drop_table('achievement_translation')
    op.drop_table('achievement_set_translation')
    op.drop_table('achievement')
    op.drop_table('achievement_set')
    op.drop_table('game_translation')
    op.drop_table('game')
    op.execute("DROP TYPE platform")
    op.execute("DROP TYPE app_type")
    op.execute("DROP TYPE language")
