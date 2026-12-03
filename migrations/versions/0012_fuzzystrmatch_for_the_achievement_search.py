"""fuzzystrmatch for the achievement search

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-04 00:41:26.324011

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """levenshtein_less_equal() for the typing errors in AchievementSearchRepository. Ships with PostgreSQL (contrib)
    and is trusted, so the owner of the database can create it."""
    op.execute('CREATE EXTENSION fuzzystrmatch')


def downgrade() -> None:
    """Downgrade schema."""
    op.execute('DROP EXTENSION fuzzystrmatch')
