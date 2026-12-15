"""grant rights to the web and worker roles

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-13 18:55:27.353356

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '0019'
down_revision: Union[str, Sequence[str], None] = '0018'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


WEB_ROLE = "app_web"
WORKER_ROLE = "app_worker"
TABLE_RIGHTS = "SELECT, INSERT, UPDATE, DELETE"
# All but the web app's users, their roles and links, and the groups
WORKER_TABLES = (
    "game", "game_translation", "achievement_set", "achievement_set_translation", "achievement", "achievement_translation",
    "player_account", "owned_game", "unlocked_achievement", "skipped_app", "sync_run", "sync_failed_game",
)
WORKER_SEQUENCES = ("player_account_id_seq", "sync_run_id_seq")


def upgrade() -> None:
    """Rights for the roles of the web app and the worker; neither may create or change tables.

    The production compose creates both roles with a login before the first migration. Elsewhere (development
    database, test containers) they are created here without one, so the rights can be granted and tested.
    """
    for role in (WEB_ROLE, WORKER_ROLE):
        op.execute(
            f"DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{role}') "
            f"THEN CREATE ROLE {role} NOLOGIN; END IF; END $$"
        )

    op.execute(f"GRANT {TABLE_RIGHTS} ON ALL TABLES IN SCHEMA public TO {WEB_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {WEB_ROLE}")
    op.execute(f"REVOKE ALL ON alembic_version FROM {WEB_ROLE}")
    # Tables of later migrations, as long as the same role runs them
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT {TABLE_RIGHTS} ON TABLES TO {WEB_ROLE}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {WEB_ROLE}")

    # No default privileges: a later table the worker needs gets its GRANT in its own migration
    op.execute(f"GRANT {TABLE_RIGHTS} ON {', '.join(WORKER_TABLES)} TO {WORKER_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {', '.join(WORKER_SEQUENCES)} TO {WORKER_ROLE}")


def downgrade() -> None:
    """Takes the rights back. The roles stay: they belong to the whole server and in production carry the login."""
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM {WEB_ROLE}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM {WEB_ROLE}")
    for role in (WEB_ROLE, WORKER_ROLE):
        op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {role}")
        op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {role}")
