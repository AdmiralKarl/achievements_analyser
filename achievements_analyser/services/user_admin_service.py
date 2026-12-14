"""Managing the web users (T14).

Rule (PLAN_frontend/PLAN.md, T14; CONVENTIONS.md §11): no role manages its own kind. Admins are untouchable in the web,
also for themselves; an admin manages everyone else and grants every other role. A user manager manages only users
without a role and grants nothing. A user may have several roles.
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Optional, Protocol

from achievements_analyser.api_dto.user_admin_dto import ManagedUser, Refusal, StoredUser
from achievements_analyser.core.user_enums import RoleName


class UnknownUserError(LookupError):
    pass


class NotAllowedError(Exception):
    """The logged-in user may not manage this user or grant this role."""


class UsernameTakenError(Exception):
    pass


@dataclass(slots=True, frozen=True)
class Actor:
    user_id: int
    roles: frozenset[str]


@dataclass(slots=True, frozen=True)
class ConsoleDeletion:
    """A user about to be deleted on the command line; groups and links go with them."""

    user: StoredUser
    last_admin: bool


def refusal(actor_roles: Collection[str], target_roles: Collection[str]) -> Optional[Refusal]:
    if RoleName.ADMIN in target_roles:
        return Refusal.ADMIN
    if RoleName.ADMIN in actor_roles or (RoleName.USER_MANAGER in actor_roles and not target_roles):
        return None
    return Refusal.HAS_ROLE


def grantable_roles(actor_roles: Collection[str]) -> list[RoleName]:
    """An admin grants every other role, a new one too; admin itself is only given on the command line."""
    return [role for role in RoleName if role is not RoleName.ADMIN] if RoleName.ADMIN in actor_roles else []


class WebUserStore(Protocol):
    """What UserAdminService needs from the database. WebUserRepository is the implementation."""

    def users(self) -> list[StoredUser]: ...

    def user(self, user_id: int, lock: bool = False) -> Optional[StoredUser]: ...

    def add(self, username: str, password_hash: str, roles: Collection[RoleName]) -> Optional[int]:
        """The id of the new, active user; None if the name is taken, whatever the case."""
        ...

    def set_roles(self, user_id: int, roles: Collection[RoleName]) -> None:
        """Exactly these roles afterwards; an empty collection takes every role away."""
        ...

    def set_active(self, user_id: int, active: bool) -> None:
        """Deactivating also ends all sessions of the user."""
        ...

    def set_password(self, user_id: int, password_hash: str) -> None:
        """Also ends all sessions and the lock of the user."""
        ...

    def unlock(self, user_id: int) -> None: ...

    def remove(self, user_id: int) -> None:
        """Their groups, linked accounts and roles go with them."""
        ...


class UserAdminService:
    def __init__(self, store: WebUserStore) -> None:
        self._store = store

    def users(self, actor: Actor) -> list[ManagedUser]:
        return [self._managed(actor, user) for user in self._store.users()]

    def create(self, actor: Actor, username: str, password_hash: str, roles: frozenset[RoleName]) -> ManagedUser:
        self._check_grantable(actor, roles)
        user_id = self._store.add(username, password_hash, roles)
        if user_id is None:
            raise UsernameTakenError(username)
        return self._managed(actor, self._found(user_id))

    def set_roles(self, actor: Actor, user_id: int, roles: frozenset[RoleName]) -> None:
        self._check_manageable(actor, user_id)
        self._check_grantable(actor, roles)
        self._store.set_roles(user_id, roles)

    def set_active(self, actor: Actor, user_id: int, active: bool) -> None:
        self._check_manageable(actor, user_id)
        self._store.set_active(user_id, active)

    def set_password(self, actor: Actor, user_id: int, password_hash: str) -> None:
        self._check_manageable(actor, user_id)
        self._store.set_password(user_id, password_hash)

    def unlock(self, actor: Actor, user_id: int) -> None:
        self._check_manageable(actor, user_id)
        self._store.unlock(user_id)

    def delete(self, actor: Actor, user_id: int) -> None:
        self._check_manageable(actor, user_id)
        self._store.remove(user_id)

    def console_deletion(self, user_id: int) -> ConsoleDeletion:
        """Only for the command line: no role check, admins included."""
        user = self._found(user_id)
        admins = [other.user_id for other in self._store.users() if RoleName.ADMIN in other.roles]
        return ConsoleDeletion(user, last_admin=admins == [user_id])

    def delete_from_console(self, user_id: int) -> None:
        """Only for the command line: no role check, admins included."""
        self._found(user_id, lock=True)
        self._store.remove(user_id)

    def user(self, actor: Actor, user_id: int) -> ManagedUser:
        return self._managed(actor, self._found(user_id))

    def _check_manageable(self, actor: Actor, user_id: int) -> None:
        # Locks the row, so the roles cannot change between this check and the change itself
        if refusal(actor.roles, self._found(user_id, lock=True).roles) is not None:
            raise NotAllowedError(user_id)

    @staticmethod
    def _check_grantable(actor: Actor, roles: frozenset[RoleName]) -> None:
        if not roles <= set(grantable_roles(actor.roles)):
            raise NotAllowedError(sorted(roles))

    def _found(self, user_id: int, lock: bool = False) -> StoredUser:
        user = self._store.user(user_id, lock)
        if user is None:
            raise UnknownUserError(user_id)
        return user

    @staticmethod
    def _managed(actor: Actor, user: StoredUser) -> ManagedUser:
        return ManagedUser.of(user, refusal(actor.roles, user.roles))
