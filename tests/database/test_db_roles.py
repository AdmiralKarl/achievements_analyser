"""The restricted database roles of the web app and the worker (migration 0019), partly checked as those roles."""

from datetime import timedelta
from typing import Final

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from achievements_analyser.core.account_dto import AccountProfile, Privacy
from achievements_analyser.core.account_enums import Platform
from achievements_analyser.database.models.all_models import ALL_METADATA
from achievements_analyser.database.repositories.account_repository import AccountRepository
from achievements_analyser.database.repositories.sync_repository import SyncRepository

pytestmark = pytest.mark.db

WEB_ROLE: Final = "app_web"
WORKER_ROLE: Final = "app_worker"
# Users, their roles and links, groups, dates entered by hand: only the web app works with them
WEB_ONLY_TABLES: Final = frozenset(
    {
        "web_user", "role", "web_user_role", "web_user_linked_account", "account_group", "account_group_member",
        "achievement_update", "achievement_available_since",
    }
)
TABLE_RIGHTS: Final = frozenset({"SELECT", "INSERT", "UPDATE", "DELETE"})


def _rights(session: Session, role: str, table: str) -> set[str]:
    query = text("SELECT has_table_privilege(:role, :table, :right)")
    return {right for right in TABLE_RIGHTS if session.scalar(query, {"role": role, "table": table, "right": right})}


def _may_use_sequences(session: Session, role: str, table: str) -> bool:
    sequences = [
        session.scalar(text("SELECT pg_get_serial_sequence(:table, :column)"), {"table": table, "column": column.name})
        for column in ALL_METADATA.tables[table].columns
    ]
    query = text("SELECT has_sequence_privilege(:role, :sequence, 'USAGE')")
    return all(session.scalar(query, {"role": role, "sequence": sequence}) for sequence in sequences if sequence)


def _act_as(session: Session, role: str) -> None:
    # Ends with the test's transaction
    session.execute(text(f"SET LOCAL ROLE {role}"))


def test_the_web_app_may_change_the_rows_of_every_table(session: Session) -> None:
    assert {table: _rights(session, WEB_ROLE, table) for table in ALL_METADATA.tables} == dict.fromkeys(
        ALL_METADATA.tables, TABLE_RIGHTS
    )
    assert all(_may_use_sequences(session, WEB_ROLE, table) for table in ALL_METADATA.tables)


def test_the_worker_may_change_every_table_but_those_of_the_web_app(session: Session) -> None:
    # A new table the worker needs gets its GRANT in its own migration; one only for the web app goes into WEB_ONLY_TABLES
    expected = {table: set() if table in WEB_ONLY_TABLES else TABLE_RIGHTS for table in ALL_METADATA.tables}
    assert {table: _rights(session, WORKER_ROLE, table) for table in ALL_METADATA.tables} == expected
    assert all(_may_use_sequences(session, WORKER_ROLE, table) for table in ALL_METADATA.tables.keys() - WEB_ONLY_TABLES)


def test_neither_role_may_touch_the_migration_version(session: Session) -> None:
    assert _rights(session, WEB_ROLE, "alembic_version") == set()
    assert _rights(session, WORKER_ROLE, "alembic_version") == set()


@pytest.mark.parametrize("role", [WEB_ROLE, WORKER_ROLE])
def test_the_roles_cannot_create_tables(session: Session, role: str) -> None:
    _act_as(session, role)
    with pytest.raises(ProgrammingError, match="permission denied"):
        session.execute(text("CREATE TABLE intruder (id integer)"))


def test_the_worker_cannot_read_the_web_users(session: Session) -> None:
    _act_as(session, WORKER_ROLE)
    with pytest.raises(ProgrammingError, match="permission denied"):
        session.execute(text("SELECT count(*) FROM web_user"))


def test_the_worker_saves_an_account_and_queues_its_sync(session: Session) -> None:
    _act_as(session, WORKER_ROLE)
    profile = AccountProfile("76561198000000001", "Dave6767", last_logoff=None, avatar_url=None)
    AccountRepository(session).save_account(Platform.STEAM, profile, Privacy(profile_public=True, game_details_public=True), "Dave")

    assert SyncRepository(session).enqueue_due(timedelta(hours=24)) == 1
