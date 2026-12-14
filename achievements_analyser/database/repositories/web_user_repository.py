"""Database access for the web users beyond what Flask-Security's datastore does. The caller commits."""

import uuid
from collections import defaultdict
from collections.abc import Collection
from datetime import timedelta
from typing import Final, Optional, Protocol

from sqlalchemy import case, delete, func, insert, literal, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.user_admin_dto import StoredUser, UserAccount, UserGroup
from achievements_analyser.database.models.game_models import PlayerAccount
from achievements_analyser.database.models.group_models import AccountGroup
from achievements_analyser.database.models.user_models import (
    WEB_USER_ROLE,
    Role,
    RoleName,
    WebUser,
    WebUserLinkedAccount,
)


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


class WebUserRepository:
    USERNAME_INDEX: Final = "ix_web_user_username_lower"

    def __init__(self, session: Session) -> None:
        self._session = session

    def count_failed_login(self, user_id: int, max_failures: int, lock_duration: timedelta) -> bool:
        """Count one wrong password; the one that reaches max_failures locks the user and starts the count over.

        Counted by the database in one statement: parallel attempts wait for each other's row lock, so none is lost.
        A count computed in Python would read the same value in all of them, because the slow password check lies
        between reading and writing. While the user is locked nothing is counted, so guessing cannot extend the lock.
        Returns whether this failure locked the user. Not committed.
        """
        reached = WebUser.failed_login_count + 1 >= max_failures
        count = self._session.scalars(
            update(WebUser)
            .where(WebUser.id == user_id, or_(WebUser.locked_until.is_(None), WebUser.locked_until <= func.now()))
            .values(
                failed_login_count=case((reached, 0), else_=WebUser.failed_login_count + 1),
                # The database clock, like every stored time (CONVENTIONS.md §11)
                locked_until=case((reached, func.now() + lock_duration), else_=WebUser.locked_until),
            )
            .returning(WebUser.failed_login_count)
        ).one_or_none()
        # None: locked already, nothing counted. Only a lock sets the count back to 0, every other failure counts up.
        return count == 0

    def users(self) -> list[StoredUser]:
        return self._stored()

    def user(self, user_id: int, lock: bool = False) -> Optional[StoredUser]:
        found = self._stored(user_id, lock)
        return found[0] if found else None

    def add(self, username: str, password_hash: str, roles: Collection[RoleName]) -> Optional[int]:
        try:
            # A savepoint: after a taken name the caller's transaction goes on, and no error with the name is logged
            with self._session.begin_nested():
                user_id = self._session.scalars(
                    insert(WebUser)
                    .values(username=username, password=password_hash, active=True, fs_uniquifier=self._uniquifier())
                    .returning(WebUser.id)
                ).one()
        except IntegrityError as error:
            if self.USERNAME_INDEX not in str(error.orig):
                raise
            return None
        self.set_roles(user_id, roles)
        return user_id

    def rename(self, user_id: int, username: str) -> bool:
        """False if the name is taken, whatever the case. Like add, in a savepoint, so nothing with the name is logged."""
        try:
            with self._session.begin_nested():
                self._update(user_id, username=username)
        except IntegrityError as error:
            if self.USERNAME_INDEX not in str(error.orig):
                raise
            return False
        return True

    def set_roles(self, user_id: int, roles: Collection[RoleName]) -> None:
        self._session.execute(delete(WEB_USER_ROLE).where(WEB_USER_ROLE.c.web_user_id == user_id))
        if roles:
            role_ids = select(literal(user_id), Role.id).where(Role.name.in_(roles))
            self._session.execute(insert(WEB_USER_ROLE).from_select(["web_user_id", "role_id"], role_ids))

    def set_active(self, user_id: int, active: bool) -> None:
        values: dict[str, object] = {"active": active}
        if not active:
            values["fs_uniquifier"] = self._uniquifier()
        self._update(user_id, **values)

    def set_password(self, user_id: int, password_hash: str) -> None:
        self._update(user_id, password=password_hash, fs_uniquifier=self._uniquifier(), failed_login_count=0, locked_until=None)

    def unlock(self, user_id: int) -> None:
        self._update(user_id, failed_login_count=0, locked_until=None)

    def remove(self, user_id: int) -> None:
        # Groups, linked accounts and roles: ON DELETE CASCADE
        self._session.execute(delete(WebUser).where(WebUser.id == user_id))

    def _update(self, user_id: int, **values: object) -> None:
        self._session.execute(update(WebUser).where(WebUser.id == user_id).values(**values))

    @staticmethod
    def _uniquifier() -> str:
        # Like Flask-Security's own; a new one ends every session of the user (it is part of the session cookie)
        return uuid.uuid4().hex

    def _stored(self, user_id: Optional[int] = None, lock: bool = False) -> list[StoredUser]:
        users = select(
            WebUser.id,
            WebUser.username,
            WebUser.active,
            case((WebUser.locked_until > func.now(), WebUser.locked_until)).label("locked_until"),
            WebUser.created_at,
        ).order_by(func.lower(WebUser.username))
        roles = select(WEB_USER_ROLE.c.web_user_id, Role.name).join(Role).order_by(Role.name)
        accounts = (
            select(WebUserLinkedAccount.web_user_id, PlayerAccount.id, PlayerAccount.name)
            .join(PlayerAccount)
            .order_by(WebUserLinkedAccount.linked_at, PlayerAccount.id)
        )
        groups = select(AccountGroup.created_by, AccountGroup.id, AccountGroup.name).order_by(func.lower(AccountGroup.name))
        if user_id is not None:
            users = users.where(WebUser.id == user_id)
            roles = roles.where(WEB_USER_ROLE.c.web_user_id == user_id)
            accounts = accounts.where(WebUserLinkedAccount.web_user_id == user_id)
            groups = groups.where(AccountGroup.created_by == user_id)
        if lock:
            users = users.with_for_update()

        rows = self._session.execute(users).all()
        role_names: defaultdict[int, list[str]] = defaultdict(list)
        for owner, name in self._session.execute(roles):
            role_names[owner].append(name)
        linked: defaultdict[int, list[UserAccount]] = defaultdict(list)
        for owner, account_id, name in self._session.execute(accounts):
            linked[owner].append(UserAccount(account_id, name))
        created: defaultdict[int, list[UserGroup]] = defaultdict(list)
        for owner, group_id, name in self._session.execute(groups):
            created[owner].append(UserGroup(group_id, name))
        return [
            StoredUser(row.id, row.username, role_names[row.id], row.active, row.locked_until, row.created_at,
                       linked[row.id], created[row.id])
            for row in rows
        ]
