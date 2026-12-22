"""add achievement internal_key and first_seen_at

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-22 16:50:59.490512

"""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0022'
down_revision: Union[str, Sequence[str], None] = '0021'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('achievement', sa.Column('internal_key', sa.Integer(), nullable=True))
    op.add_column('achievement', sa.Column('first_seen_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('achievement', 'first_seen_at')
    op.drop_column('achievement', 'internal_key')
