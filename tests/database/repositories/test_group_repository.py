"""GroupRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from typing import Optional

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.group_dto import Group
from achievements_analyser.core.account_enums import AccountVisibility
from achievements_analyser.core.game_enums import Platform
from achievements_analyser.database.models.game_models import PlayerAccount
from achievements_analyser.database.models.group_models import AccountGroup
from achievements_analyser.database.models.user_models import WebUser
from achievements_analyser.database.repositories.group_repository import GroupRepository

pytestmark = pytest.mark.db


@pytest.fixture
def user(session: Session) -> int:
    user = WebUser(username="alice", password="hash", active=True, fs_uniquifier="alice")
    session.add(user)
    session.flush()
    return user.id


def _add_account(session: Session, name: str, *, is_public: bool = True, game_details_public: Optional[bool] = True) -> int:
    account = PlayerAccount(
        platform=Platform.STEAM,
        external_id=name,
        name=name,
        display_name=f"steam {name}",
        is_public=is_public,
        game_details_public=game_details_public,
        avatar_url=f"{name}.jpg",
    )
    session.add(account)
    session.flush()
    return account.id


def _names(group: Group) -> tuple[Optional[str], list[str]]:
    return group.name, [member.name for member in group.members]


def test_groups_by_name_with_their_members(session: Session, user: int) -> None:
    repository = GroupRepository(session)
    assert repository.groups() == []
    carol, alice, bob = (_add_account(session, name) for name in ("Carol", "Alice", "Bob"))

    second = repository.add("koop", user, {alice, bob})
    first = repository.add("Familie", user, {carol, alice})
    session.add(AccountGroup(name="Zu leer", created_by=user))
    session.flush()

    groups = repository.groups()
    assert [_names(group) for group in groups] == [("Familie", ["Alice", "Carol"]), ("koop", ["Alice", "Bob"]), ("Zu leer", [])]
    assert [group.group_id for group in groups][:2] == [first, second]
    assert second is not None
    assert repository.group(second) == groups[1]
    assert repository.group(second + 100) is None


def test_members_say_why_they_are_left_out(session: Session) -> None:
    visible, private = _add_account(session, "A"), _add_account(session, "B", is_public=False)
    hidden, unknown = _add_account(session, "C", game_details_public=False), _add_account(session, "D", game_details_public=None)

    members = GroupRepository(session).accounts([unknown, hidden, private, visible, 10**6])

    assert [(member.account_id, member.left_out) for member in members] == [
        (visible, None),
        (private, AccountVisibility.PROFILE_PRIVATE),
        (hidden, AccountVisibility.GAME_DETAILS_HIDDEN),
        (unknown, AccountVisibility.UNKNOWN),
    ]
    assert (members[0].display_name, members[0].avatar_url) == ("steam A", "A.jpg")


def test_a_taken_name_changes_nothing(session: Session, user: int) -> None:
    repository = GroupRepository(session)
    alice, bob, carol = (_add_account(session, name) for name in ("Alice", "Bob", "Carol"))
    repository.add("Familie", user, {alice, bob})
    koop = repository.add("Koop", user, {alice, bob})
    assert koop is not None

    assert repository.add("KOOP", user, {alice, bob}) is None
    assert repository.change(koop, "familie", {alice, carol}) is False

    # The transaction goes on, and nothing of the refused changes is left
    assert [_names(group) for group in repository.groups()] == [("Familie", ["Alice", "Bob"]), ("Koop", ["Alice", "Bob"])]


def test_only_a_taken_name_is_expected(session: Session, user: int) -> None:
    with pytest.raises(IntegrityError, match="fk_account_group_created_by_web_user"):
        GroupRepository(session).add("group", user + 100, [])


def test_change_sets_name_and_members(session: Session, user: int) -> None:
    repository = GroupRepository(session)
    alice, bob, carol = (_add_account(session, name) for name in ("Alice", "Bob", "Carol"))
    group_id = repository.add("group", user, {alice, bob})
    assert group_id is not None

    assert repository.change(group_id, "GROUP", {bob, carol}) is True

    group = repository.group(group_id)
    assert group is not None
    assert _names(group) == ("GROUP", ["Bob", "Carol"])


def test_remove_keeps_the_accounts(session: Session, user: int) -> None:
    repository = GroupRepository(session)
    alice, bob = _add_account(session, "Alice"), _add_account(session, "Bob")
    group_id = repository.add("group", user, {alice, bob})
    assert group_id is not None

    assert repository.remove(group_id) is True
    assert repository.remove(group_id) is False

    assert repository.groups() == []
    assert session.scalars(select(PlayerAccount.id).order_by(PlayerAccount.id)).all() == [alice, bob]
