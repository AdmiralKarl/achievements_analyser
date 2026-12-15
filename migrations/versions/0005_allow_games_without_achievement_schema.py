"""allow games without achievement schema

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-25 12:46:15.509833

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column('game', 'schema_version',
               existing_type=sa.INTEGER(),
               nullable=True)
    op.alter_column('game', 'schema_hash',
               existing_type=sa.BIGINT(),
               nullable=True)
    # Not detected by autogenerate: a schema has both values or none
    op.create_check_constraint(op.f('ck_game_schema_state'), 'game', '(schema_version IS NULL) = (schema_hash IS NULL)')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f('ck_game_schema_state'), 'game', type_='check')
    # Games without schema cannot stay once the columns are NOT NULL again. Their owned games go first
    # (owned_game -> game is ON DELETE RESTRICT); they have no achievements, so no unlocks reference them.
    # Translations go with the game (ON DELETE CASCADE).
    op.execute('DELETE FROM owned_game WHERE app_id IN (SELECT app_id FROM game WHERE schema_version IS NULL)')
    op.execute('DELETE FROM game WHERE schema_version IS NULL')
    op.alter_column('game', 'schema_hash',
               existing_type=sa.BIGINT(),
               nullable=False)
    op.alter_column('game', 'schema_version',
               existing_type=sa.INTEGER(),
               nullable=False)
