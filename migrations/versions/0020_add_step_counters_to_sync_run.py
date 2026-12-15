"""add step counters to sync_run

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-14 17:24:53.924090

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0020'
down_revision: Union[str, Sequence[str], None] = '0019'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('sync_run', sa.Column('planned_imports', sa.Integer(), server_default='0', nullable=False))
    op.add_column('sync_run', sa.Column('imports_done', sa.Integer(), server_default='0', nullable=False))
    op.add_column('sync_run', sa.Column('planned_links', sa.Integer(), server_default='0', nullable=False))
    op.add_column('sync_run', sa.Column('links_done', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('sync_run', 'links_done')
    op.drop_column('sync_run', 'planned_links')
    op.drop_column('sync_run', 'imports_done')
    op.drop_column('sync_run', 'planned_imports')
