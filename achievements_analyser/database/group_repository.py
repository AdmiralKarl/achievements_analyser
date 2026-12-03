"""Groups of player accounts (account_group, account_group_member). Writes nothing on its own: the caller commits."""

from collections.abc import Collection
from typing import Any, Optional, Protocol

from sqlalchemy import Row, Select, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.database.account_visibility import hides_achievements
from achievements_analyser.database.group_models import AccountGroup, AccountGroupMember
from achievements_analyser.database.models import PlayerAccount
from achievements_analyser.group_dto import Group, GroupMember, LeftOut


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


class GroupRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def groups(self) -> list[Group]:
        groups = self._session.execute(
            select(AccountGroup.id, AccountGroup.name).order_by(func.lower(AccountGroup.name), AccountGroup.id)
        ).all()
        members: dict[int, list[GroupMember]] = {group_id: [] for group_id, _ in groups}
        rows = self._session.execute(
            self._members()
            .add_columns(AccountGroupMember.group_id)
            .join(AccountGroupMember, AccountGroupMember.account_id == PlayerAccount.id)
        ).all()
        for row in rows:
            # A group created between the two queries is not in this answer yet
            if row.group_id in members:
                members[row.group_id].append(self._member(row))
        return [Group(group_id, name, members[group_id]) for group_id, name in groups]

    def group(self, group_id: int) -> Optional[Group]:
        name = self._session.scalar(select(AccountGroup.name).where(AccountGroup.id == group_id))
        if name is None:
            return None
        rows = self._session.execute(
            self._members()
            .join(AccountGroupMember, AccountGroupMember.account_id == PlayerAccount.id)
            .where(AccountGroupMember.group_id == group_id)
        ).all()
        return Group(group_id, name, [self._member(row) for row in rows])

    def accounts(self, account_ids: Collection[int]) -> list[GroupMember]:
        rows = self._session.execute(self._members().where(PlayerAccount.id.in_(account_ids))).all()
        return [self._member(row) for row in rows]

    def add(self, name: str, created_by: int, account_ids: Collection[int]) -> Optional[int]:
        try:
            # A savepoint: after a refused name the caller's transaction goes on
            with self._session.begin_nested():
                group_id = self._session.scalars(
                    insert(AccountGroup).values(name=name, created_by=created_by).returning(AccountGroup.id)
                ).one()
        except IntegrityError as error:
            self._raise_unless_name_taken(error)
            return None
        self._add_members(group_id, account_ids)
        return group_id

    def change(self, group_id: int, name: str, account_ids: Collection[int]) -> bool:
        try:
            with self._session.begin_nested():
                self._session.execute(update(AccountGroup).where(AccountGroup.id == group_id).values(name=name))
        except IntegrityError as error:
            self._raise_unless_name_taken(error)
            return False
        self._session.execute(delete(AccountGroupMember).where(AccountGroupMember.group_id == group_id))
        self._add_members(group_id, account_ids)
        return True

    def remove(self, group_id: int) -> bool:
        # The members go with it (ON DELETE CASCADE)
        removed = self._session.scalar(delete(AccountGroup).where(AccountGroup.id == group_id).returning(AccountGroup.id))
        return removed is not None

    def _add_members(self, group_id: int, account_ids: Collection[int]) -> None:
        self._session.execute(
            insert(AccountGroupMember), [{"group_id": group_id, "account_id": account_id} for account_id in account_ids]
        )

    @staticmethod
    def _raise_unless_name_taken(error: IntegrityError) -> None:
        """Only the unique index on the name is expected; e.g. a creator deleted meanwhile stays an error."""
        if "ix_account_group_name_lower" not in str(error.orig):
            raise error

    @staticmethod
    def _members() -> Select[*tuple[Any, ...]]:
        return select(
            PlayerAccount.id,
            PlayerAccount.name,
            PlayerAccount.display_name,
            PlayerAccount.avatar_url,
            PlayerAccount.last_fetched_at,
            PlayerAccount.is_public,
            hides_achievements().label("hides_achievements"),
        ).order_by(PlayerAccount.name, PlayerAccount.id)

    @staticmethod
    def _member(row: Row[Any]) -> GroupMember:
        left_out = None
        if not row.is_public:
            left_out = LeftOut.PRIVATE
        elif row.hides_achievements:
            left_out = LeftOut.HIDDEN
        return GroupMember(row.id, row.name, row.display_name, row.avatar_url, row.last_fetched_at, left_out)
