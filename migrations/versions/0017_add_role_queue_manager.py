"""add role queue_manager

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-12 15:01:16.413573

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0017'
down_revision: Union[str, Sequence[str], None] = '0016'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """The name is written out, not imported from RoleName: the migration must not change with the enum."""
    op.execute("INSERT INTO role (name, description) VALUES ('queue_manager', 'Runs the task queue')")


def downgrade() -> None:
    """ON DELETE CASCADE removes only the web_user_role rows, the users stay."""
    op.execute("DELETE FROM role WHERE name = 'queue_manager'")
