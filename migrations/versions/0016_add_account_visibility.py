"""add account visibility

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-11 16:28:10.056579

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0016'
down_revision: Union[str, Sequence[str], None] = '0015'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('player_account', sa.Column('game_details_public', sa.Boolean(), nullable=True))
    op.add_column('player_account', sa.Column('visibility_checked_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('player_account', sa.Column('hidden_since', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('player_account', 'hidden_since')
    op.drop_column('player_account', 'visibility_checked_at')
    op.drop_column('player_account', 'game_details_public')
