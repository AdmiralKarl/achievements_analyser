"""Groups of player accounts whose achievements are looked at together, and comparisons that are not stored (T12).

Rules (PLAN_frontend/PLAN.md, T12):
- Every web user sees, changes and deletes every group; who created it makes no difference.
- A group has 2 to 10 members and a name no other group has, whatever the case.
- An account whose achievements are not visible cannot be added. One that is in a group already may stay when
  the group is changed: it counts again as soon as it is visible.
- A comparison is the same for accounts named in the address, without a name and an id.
"""

import unicodedata
from collections.abc import Collection
from typing import Final, Optional, Protocol

from achievements_analyser.api_dto.group_dto import Group, GroupMember


class UnknownGroupError(LookupError):
    """There is no group with this id."""


class UnknownMemberError(LookupError):
    """One of the accounts does not exist."""


class InvalidGroupNameError(ValueError):
    """Empty, too long, or with characters that cannot be stored."""


class InvalidMembersError(ValueError):
    """Too few or too many accounts, or one that cannot be added because its achievements are not visible."""


class GroupNameTakenError(Exception):
    """Another group has this name, whatever the case."""


class GroupStore(Protocol):
    """What GroupService needs from the database. GroupRepository is the implementation."""

    def groups(self) -> list[Group]:
        """Every group, by name."""
        ...

    def group(self, group_id: int) -> Optional[Group]: ...

    def accounts(self, account_ids: Collection[int]) -> list[GroupMember]:
        """These accounts as members, by name; unknown ids are missing."""
        ...

    def add(self, name: str, created_by: int, account_ids: Collection[int]) -> Optional[int]:
        """The id of the new group; None if another one has this name, whatever the case."""
        ...

    def change(self, group_id: int, name: str, account_ids: Collection[int]) -> bool:
        """Give an existing group this name and exactly these members. False if another one has the name."""
        ...

    def remove(self, group_id: int) -> bool:
        """False if there is no such group."""
        ...


class GroupService:
    MAX_NAME_LENGTH: Final = 50  # as account_group.name
    MIN_MEMBERS: Final = 2
    MAX_MEMBERS: Final = 10

    def __init__(self, store: GroupStore) -> None:
        self._store = store

    def groups(self) -> list[Group]:
        """Every group, by name."""
        return self._store.groups()

    def group(self, group_id: int) -> Group:
        """Raises UnknownGroupError."""
        group = self._store.group(group_id)
        if group is None:
            raise UnknownGroupError(group_id)
        return group

    def comparison(self, account_ids: Collection[int]) -> Group:
        """These accounts as if they were a group. Raises InvalidMembersError and UnknownMemberError."""
        wanted = self._checked_count(account_ids)
        members = self._store.accounts(wanted)
        if len(members) < len(wanted):
            raise UnknownMemberError(sorted(wanted - {member.account_id for member in members}))
        return Group(group_id=None, name=None, members=members)

    def create(self, web_user_id: int, name: str, account_ids: Collection[int]) -> Group:
        """Raises InvalidGroupNameError, GroupNameTakenError, InvalidMembersError and UnknownMemberError."""
        wanted_name = self._checked_name(name)
        wanted = self._checked_members(account_ids, already_in=frozenset())
        group_id = self._store.add(wanted_name, web_user_id, wanted)
        if group_id is None:
            raise GroupNameTakenError(wanted_name)
        return self.group(group_id)

    def change(self, group_id: int, name: str, account_ids: Collection[int]) -> Group:
        """Give the group this name and exactly these members. Raises UnknownGroupError and what `create` raises."""
        already_in = frozenset(member.account_id for member in self.group(group_id).members)
        wanted_name = self._checked_name(name)
        wanted = self._checked_members(account_ids, already_in)
        if not self._store.change(group_id, wanted_name, wanted):
            raise GroupNameTakenError(wanted_name)
        return self.group(group_id)

    def delete(self, group_id: int) -> None:
        """Deletes it for everyone; its accounts stay. Raises UnknownGroupError."""
        if not self._store.remove(group_id):
            raise UnknownGroupError(group_id)

    def _checked_name(self, name: str) -> str:
        stripped = name.strip()
        # PostgreSQL cannot store NUL characters and lone surrogates, and no other control character belongs in a name.
        # Not str.isprintable(): it refuses the joiners many emojis are made with.
        if not 0 < len(stripped) <= self.MAX_NAME_LENGTH or any(unicodedata.category(char) in ("Cc", "Cs") for char in stripped):
            raise InvalidGroupNameError
        return stripped

    def _checked_count(self, account_ids: Collection[int]) -> frozenset[int]:
        wanted = frozenset(account_ids)
        if not self.MIN_MEMBERS <= len(wanted) <= self.MAX_MEMBERS:
            raise InvalidMembersError(f"{len(wanted)} members")
        return wanted

    def _checked_members(self, account_ids: Collection[int], already_in: frozenset[int]) -> frozenset[int]:
        members = self.comparison(account_ids).members
        not_allowed = [member.account_id for member in members if member.left_out is not None and member.account_id not in already_in]
        if not_allowed:
            raise InvalidMembersError(f"achievements not visible: {not_allowed}")
        return frozenset(member.account_id for member in members)
