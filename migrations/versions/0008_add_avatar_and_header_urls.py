"""add avatar and header urls

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-26 17:24:03.031965

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Existing rows stay NULL until the next account sync or game import fills them
    op.add_column('game', sa.Column('header_url', sa.String(), nullable=True))
    op.add_column('player_account', sa.Column('avatar_url', sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('player_account', 'avatar_url')
    op.drop_column('game', 'header_url')
