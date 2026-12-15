"""add skipped_app

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-25 13:15:04.866592

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('skipped_app',
    sa.Column('app_id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('reason', sa.Enum('store_unavailable', 'unsupported_type', name='skip_reason'), nullable=False),
    sa.Column('detail', sa.String(), nullable=True),
    sa.Column('achievement_count', sa.Integer(), nullable=False),
    sa.Column('checked_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('app_id', name=op.f('pk_skipped_app'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('skipped_app')
    # create_table created the enum type, but drop_table does not drop it
    op.execute("DROP TYPE skip_reason")
