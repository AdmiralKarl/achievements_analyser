"""GroupService with a fake database (no Docker needed)."""

from collections.abc import Collection
from datetime import UTC, datetime
from typing import Final, Optional

import pytest

from achievements_analyser.api_dto.group_dto import Group, GroupMember
from achievements_analyser.core.account_enums import AccountVisibility
from achievements_analyser.services.group_service import (
    GroupNameTakenError,
    GroupService,
    InvalidGroupNameError,
    InvalidMembersError,
    UnknownGroupError,
    UnknownMemberError,
)

USER: Final = 1
PRIVATE, HIDDEN = 20, 21
UNKNOWN: Final = 99
VISIBLE: Final = range(1, 12)  # eleven, one more than fit in a group


class FakeStore:
    """The accounts VISIBLE, PRIVATE and HIDDEN, and the groups as id → (name, account ids)."""

    def __init__(self) -> None:
        self.left_out: dict[int, Optional[AccountVisibility]] = dict.fromkeys(VISIBLE) | {PRIVATE: AccountVisibility.PROFILE_PRIVATE, HIDDEN: AccountVisibility.GAME_DETAILS_HIDDEN}
        self.stored: dict[int, tuple[str, frozenset[int]]] = {}

    def groups(self) -> list[Group]:
        return [Group(group_id, name, self.accounts(members)) for group_id, (name, members) in self.stored.items()]

    def group(self, group_id: int) -> Optional[Group]:
        return next((group for group in self.groups() if group.group_id == group_id), None)

    def accounts(self, account_ids: Collection[int]) -> list[GroupMember]:
        return [
            GroupMember(account_id, f"name {account_id}", "display", None, datetime(2026, 12, 1, tzinfo=UTC), left_out)
            for account_id, left_out in self.left_out.items()
            if account_id in account_ids
        ]

    def add(self, name: str, created_by: int, account_ids: Collection[int]) -> Optional[int]:
        assert created_by == USER
        group_id = len(self.stored) + 1
        return group_id if self.change(group_id, name, account_ids) else None

    def change(self, group_id: int, name: str, account_ids: Collection[int]) -> bool:
        if any(other != group_id and taken.lower() == name.lower() for other, (taken, _) in self.stored.items()):
            return False
        self.stored[group_id] = (name, frozenset(account_ids))
        return True

    def remove(self, group_id: int) -> bool:
        return self.stored.pop(group_id, None) is not None


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
def service(store: FakeStore) -> GroupService:
    return GroupService(store)


def _ids(group: Group) -> list[int]:
    return [member.account_id for member in group.members]


def test_create(service: GroupService) -> None:
    group = service.create(USER, "  Koop-Runde ", [2, 1, 2])

    # Spaces around the name and repeated accounts do not count
    assert (group.name, _ids(group)) == ("Koop-Runde", [1, 2])
    assert service.groups() == [group]


@pytest.mark.parametrize("name", ["", "   ", "x" * 51, "a\x00b", "a\nb", "a\ud800b"])
def test_invalid_names(service: GroupService, store: FakeStore, name: str) -> None:
    with pytest.raises(InvalidGroupNameError):
        service.create(USER, name, [1, 2])

    assert store.stored == {}


@pytest.mark.parametrize("name", ["x" * 50, "Müller & Söhne", "Familie 👨‍👩‍👧"])
def test_valid_names(service: GroupService, name: str) -> None:
    assert service.create(USER, name, [1, 2]).name == name


def test_a_name_can_only_be_used_once(service: GroupService) -> None:
    first = service.create(USER, "Koop", [1, 2])
    second = service.create(USER, "Other", [1, 2])
    assert first.group_id is not None
    assert second.group_id is not None

    with pytest.raises(GroupNameTakenError):
        service.create(USER, "KOOP", [3, 4])
    with pytest.raises(GroupNameTakenError):
        service.change(second.group_id, "koop", [1, 2])
    # Its own name in another case is free
    assert service.change(first.group_id, "KOOP", [1, 2]).name == "KOOP"


@pytest.mark.parametrize("members", [[], [1], [1, 1], list(VISIBLE)])
def test_two_to_ten_members(service: GroupService, members: list[int]) -> None:
    with pytest.raises(InvalidMembersError):
        service.create(USER, "group", members)
    with pytest.raises(InvalidMembersError):
        service.comparison(members)


def test_unknown_accounts(service: GroupService) -> None:
    with pytest.raises(UnknownMemberError):
        service.create(USER, "group", [1, UNKNOWN])
    with pytest.raises(UnknownMemberError):
        service.comparison([1, UNKNOWN])


@pytest.mark.parametrize("left_out", [PRIVATE, HIDDEN])
def test_accounts_without_visible_achievements_cannot_be_added(service: GroupService, left_out: int) -> None:
    group = service.create(USER, "group", [1, 2])
    assert group.group_id is not None

    with pytest.raises(InvalidMembersError):
        service.create(USER, "other", [1, left_out])
    with pytest.raises(InvalidMembersError):
        service.change(group.group_id, "group", [1, 2, left_out])


def test_a_member_that_became_private_may_stay_or_go_but_not_come_back(service: GroupService, store: FakeStore) -> None:
    group_id = service.create(USER, "group", [1, 2, 3]).group_id
    assert group_id is not None
    store.left_out[3] = AccountVisibility.PROFILE_PRIVATE

    renamed = service.change(group_id, "renamed", [1, 2, 3, 4])
    assert [(member.account_id, member.left_out) for member in renamed.members] == [(1, None), (2, None), (3, AccountVisibility.PROFILE_PRIVATE), (4, None)]

    assert _ids(service.change(group_id, "renamed", [1, 2])) == [1, 2]
    with pytest.raises(InvalidMembersError):
        service.change(group_id, "renamed", [1, 2, 3])


def test_a_comparison_is_not_stored(service: GroupService, store: FakeStore) -> None:
    comparison = service.comparison([2, 1, PRIVATE])

    assert (comparison.group_id, comparison.name, _ids(comparison)) == (None, None, [1, 2, PRIVATE])
    assert store.stored == {}


def test_unknown_groups(service: GroupService) -> None:
    with pytest.raises(UnknownGroupError):
        service.group(1)
    with pytest.raises(UnknownGroupError):
        service.change(1, "group", [1, 2])
    with pytest.raises(UnknownGroupError):
        service.delete(1)


def test_delete(service: GroupService, store: FakeStore) -> None:
    group_id = service.create(USER, "group", [1, 2]).group_id
    assert group_id is not None

    service.delete(group_id)

    assert store.stored == {}
