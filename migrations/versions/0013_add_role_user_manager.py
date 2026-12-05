"""add role user_manager

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-05 20:11:00.615054

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """The name is written out, not imported from RoleName: the migration must not change with the enum."""
    op.execute("INSERT INTO role (name, description) VALUES ('user_manager', 'Manages users without a role')")


def downgrade() -> None:
    """ON DELETE CASCADE removes only the web_user_role rows, the users stay."""
    op.execute("DELETE FROM role WHERE name = 'user_manager'")
