"""WebUserRepository against the PostgreSQL test container."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from achievements_analyser.core.user_enums import RoleName
from achievements_analyser.database.models.user_models import WebUser
from achievements_analyser.database.repositories.web_user_repository import WebUserRepository

pytestmark = pytest.mark.db

LOCK = timedelta(minutes=15)


def _add_user(session: Session) -> WebUser:
    user = WebUser(username="alice", password="argon2-hash", active=True, fs_uniquifier="u-alice")
    session.add(user)
    session.flush()
    return user


def test_counting_starts_from_the_stored_count(session: Session) -> None:
    """Another request counted meanwhile: its failures are kept, not overwritten with a value computed earlier."""
    user = _add_user(session)
    session.execute(update(WebUser).where(WebUser.id == user.id).values(failed_login_count=2).execution_options(synchronize_session=False))
    assert user.failed_login_count == 0  # what this request still holds in memory

    locked = WebUserRepository(session).count_failed_login(user.id, max_failures=5, lock_duration=LOCK)

    assert not locked
    assert session.scalar(select(WebUser.failed_login_count).where(WebUser.id == user.id)) == 3
    assert user.failed_login_count == 3  # the object in the session follows the database
    assert user.locked_until is None


def test_the_failure_that_reaches_the_limit_locks_and_starts_over(session: Session) -> None:
    user = _add_user(session)
    repository = WebUserRepository(session)

    results = [repository.count_failed_login(user.id, max_failures=3, lock_duration=LOCK) for _ in range(3)]

    assert results == [False, False, True]
    assert user.failed_login_count == 0
    assert user.locked_until == session.scalar(select(func.now() + LOCK))


def test_nothing_is_counted_while_locked(session: Session) -> None:
    """Otherwise every fifth wrong guess during a lock would start a new one."""
    user = _add_user(session)
    repository = WebUserRepository(session)
    for _ in range(3):
        repository.count_failed_login(user.id, max_failures=3, lock_duration=LOCK)
    locked_until = user.locked_until

    results = [repository.count_failed_login(user.id, max_failures=3, lock_duration=LOCK) for _ in range(3)]

    assert results == [False, False, False]
    assert user.failed_login_count == 0
    assert user.locked_until == locked_until


def test_counting_starts_again_once_the_lock_has_ended(session: Session) -> None:
    user = _add_user(session)
    session.execute(
        update(WebUser).where(WebUser.id == user.id).values(locked_until=func.now() - timedelta(seconds=1))
    )

    locked = WebUserRepository(session).count_failed_login(user.id, max_failures=3, lock_duration=LOCK)

    assert not locked
    assert user.failed_login_count == 1


def test_rename_refuses_a_taken_name_whatever_the_case(session: Session) -> None:
    user = _add_user(session)
    session.add(WebUser(username="carol", password="argon2-hash", active=True, fs_uniquifier="u-carol"))
    session.flush()
    repository = WebUserRepository(session)

    assert not repository.rename(user.id, "CAROL")
    # The savepoint keeps the transaction usable
    assert repository.rename(user.id, "Alice2")
    assert session.scalar(select(WebUser.username).where(WebUser.id == user.id)) == "Alice2"


def test_set_roles_replaces_all_roles(session: Session) -> None:
    user = _add_user(session)
    repository = WebUserRepository(session)

    def roles() -> list[RoleName]:
        stored = repository.user(user.id)
        assert stored is not None
        return stored.roles

    repository.set_roles(user.id, {RoleName.USER_MANAGER, RoleName.QUEUE_MANAGER})
    assert roles() == ["queue_manager", "user_manager"]
    repository.set_roles(user.id, {RoleName.QUEUE_MANAGER})
    assert roles() == ["queue_manager"]
    repository.set_roles(user.id, set())
    assert roles() == []
