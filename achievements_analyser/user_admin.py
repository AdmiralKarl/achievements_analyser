"""Managing the web users in the web (T14).

Rule (PLAN_frontend/PLAN.md, T14; CONVENTIONS.md §11): no role manages its own kind. Admins are untouchable in the web,
also for themselves; an admin manages everyone else and grants user_manager. A user manager manages only users without
a role and grants nothing.
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Optional

from achievements_analyser.database.user_models import RoleName
from achievements_analyser.database.web_user_repository import WebUserStore
from achievements_analyser.dto.user_admin import ManagedUser, Refusal, StoredUser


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


def refusal(actor_roles: Collection[str], target_roles: Collection[str]) -> Optional[Refusal]:
    if RoleName.ADMIN in target_roles:
        return Refusal.ADMIN
    if RoleName.ADMIN in actor_roles or (RoleName.USER_MANAGER in actor_roles and not target_roles):
        return None
    return Refusal.HAS_ROLE


def grantable_roles(actor_roles: Collection[str]) -> list[RoleName]:
    return [RoleName.USER_MANAGER] if RoleName.ADMIN in actor_roles else []


class UserAdminService:
    def __init__(self, store: WebUserStore) -> None:
        self._store = store

    def users(self, actor: Actor) -> list[ManagedUser]:
        return [self._managed(actor, user) for user in self._store.users()]

    def create(self, actor: Actor, username: str, password_hash: str, role: Optional[RoleName]) -> ManagedUser:
        self._check_grantable(actor, role)
        user_id = self._store.add(username, password_hash, role)
        if user_id is None:
            raise UsernameTakenError(username)
        return self._managed(actor, self._found(user_id))

    def set_role(self, actor: Actor, user_id: int, role: Optional[RoleName]) -> None:
        self._check_manageable(actor, user_id)
        self._check_grantable(actor, role)
        self._store.set_role(user_id, role)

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

    def user(self, actor: Actor, user_id: int) -> ManagedUser:
        return self._managed(actor, self._found(user_id))

    def _check_manageable(self, actor: Actor, user_id: int) -> None:
        # Locks the row, so the roles cannot change between this check and the change itself
        if refusal(actor.roles, self._found(user_id, lock=True).roles) is not None:
            raise NotAllowedError(user_id)

    @staticmethod
    def _check_grantable(actor: Actor, role: Optional[RoleName]) -> None:
        if role is not None and role not in grantable_roles(actor.roles):
            raise NotAllowedError(role)

    def _found(self, user_id: int, lock: bool = False) -> StoredUser:
        user = self._store.user(user_id, lock)
        if user is None:
            raise UnknownUserError(user_id)
        return user

    @staticmethod
    def _managed(actor: Actor, user: StoredUser) -> ManagedUser:
        return ManagedUser.of(user, refusal(actor.roles, user.roles))
