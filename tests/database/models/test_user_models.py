"""Web users and roles. The tests marked db run against a PostgreSQL test container (see conftest.py)."""

from datetime import UTC, datetime, timedelta
from typing import Optional

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.core.user_enums import RoleName
from achievements_analyser.database.models.user_models import WEB_USER_ROLE, Role, WebUser


def _user(username: str = "alice", uniquifier: str = "u-1") -> WebUser:
    return WebUser(username=username, password="argon2-hash", active=True, fs_uniquifier=uniquifier)


def _admin_role(session: Session) -> Role:
    return session.scalars(select(Role).where(Role.name == RoleName.ADMIN)).one()


@pytest.mark.parametrize(
    ("locked_until", "expected"),
    [
        (None, False),
        (datetime.now(UTC) - timedelta(minutes=1), False),
        (datetime.now(UTC) + timedelta(minutes=15), True),
    ],
)
def test_is_locked_until_the_lock_ends(locked_until: Optional[datetime], expected: bool) -> None:
    user = _user()
    user.locked_until = locked_until

    assert user.is_locked() is expected


@pytest.mark.db
def test_migrations_create_every_role_name(session: Session) -> None:
    """Fails if a RoleName member was added without the migration that inserts it."""
    assert sorted(session.scalars(select(Role.name))) == sorted(RoleName)


@pytest.mark.db
def test_user_with_role_is_stored(session: Session) -> None:
    user = _user()
    user.roles.append(_admin_role(session))
    session.add(user)
    session.flush()
    session.expire_all()

    stored = session.scalars(select(WebUser).where(WebUser.username == "alice")).one()
    assert stored.has_role(RoleName.ADMIN)
    assert stored.failed_login_count == 0
    assert stored.locked_until is None
    assert stored.created_at.tzinfo is not None


@pytest.mark.db
def test_usernames_are_unique_regardless_of_case(session: Session) -> None:
    session.add_all([_user("Alice", "u-1"), _user("alice", "u-2")])

    with pytest.raises(IntegrityError, match="ix_web_user_username_lower"):
        session.flush()


@pytest.mark.db
def test_fs_uniquifier_is_unique(session: Session) -> None:
    session.add_all([_user("erin", "same"), _user("frank", "same")])

    with pytest.raises(IntegrityError, match="uq_web_user_fs_uniquifier"):
        session.flush()


@pytest.mark.db
def test_deleting_a_user_removes_only_its_role_assignments(session: Session) -> None:
    user = _user()
    user.roles.append(_admin_role(session))
    session.add(user)
    session.flush()

    # Plain SQL, so the database's ON DELETE CASCADE does the work (the ORM would delete the rows itself)
    session.execute(delete(WebUser).where(WebUser.id == user.id))

    assert session.scalars(select(WEB_USER_ROLE.c.web_user_id)).all() == []
    assert _admin_role(session).name == RoleName.ADMIN


@pytest.mark.db
def test_deleting_a_role_keeps_its_users(session: Session) -> None:
    user = _user()
    user.roles.append(_admin_role(session))
    session.add(user)
    session.flush()

    session.execute(delete(Role).where(Role.name == RoleName.ADMIN))
    session.expire_all()

    stored = session.scalars(select(WebUser).where(WebUser.username == "alice")).one()
    assert stored.roles == []


@pytest.mark.db
def test_the_migrations_create_exactly_the_roles_the_code_knows(session: Session) -> None:
    assert set(session.scalars(select(Role.name))) == set(RoleName)
