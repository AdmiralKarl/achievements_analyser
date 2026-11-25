"""add owned_game achievements_status

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-25 21:01:15.173461

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# create_type=False: created and dropped explicitly below, never as a side effect of a column
ACHIEVEMENTS_STATUS = postgresql.ENUM('pending', 'fetched', 'hidden', 'schema_outdated', name='achievements_status', create_type=False)


def upgrade() -> None:
    """Upgrade schema."""
    # The type must exist before the column; add_column would not create it anyway
    ACHIEVEMENTS_STATUS.create(op.get_bind())
    op.add_column('owned_game', sa.Column('achievements_status', ACHIEVEMENTS_STATUS, server_default='pending', nullable=False))
    # Existing rows: fetched once means fetched. Hidden or outdated ones were not recorded and stay pending;
    # the next sync tries them again and sets their status.
    op.execute("UPDATE owned_game SET achievements_status = 'fetched' WHERE achievements_fetched_at IS NOT NULL")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('owned_game', 'achievements_status')
    ACHIEVEMENTS_STATUS.drop(op.get_bind())
