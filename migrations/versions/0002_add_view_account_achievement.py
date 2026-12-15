"""add view account_achievement

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-22 21:52:26.168447

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Every not archived achievement of every game an account owns, with whether it is unlocked.
# A plain view, so it is always current. Alembic does not know views (autogenerate neither creates nor
# compares them), so it is created and dropped here by hand; a later change needs its own migration.
# unlocks_known: false while the unlocks of the game were never fetched (never played, or the last link
# ended with SCHEMA_OUTDATED); then "not unlocked" only means "not known".
ACCOUNT_ACHIEVEMENT_VIEW = """
CREATE VIEW account_achievement AS
SELECT og.account_id,
       a.app_id,
       a.api_name,
       a.set_id,
       a.global_percent,
       ua.api_name IS NOT NULL AS unlocked,
       ua.unlocked_at,
       og.achievements_playtime IS NOT NULL AS unlocks_known
FROM owned_game og
JOIN achievement a ON a.app_id = og.app_id AND NOT a.archived
LEFT JOIN unlocked_achievement ua
       ON ua.account_id = og.account_id AND ua.app_id = a.app_id AND ua.api_name = a.api_name
"""


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(ACCOUNT_ACHIEVEMENT_VIEW)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP VIEW account_achievement")
