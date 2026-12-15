"""Who may manage whom (services/user_admin_service.py). The endpoints are tested in tests/web/views/test_admin_users_views.py."""

from collections.abc import Collection
from datetime import UTC, datetime
from typing import Optional

import pytest

from achievements_analyser.api_dto.user_admin_dto import StoredUser
from achievements_analyser.core.user_enums import Refusal, RoleName
from achievements_analyser.services.user_admin_service import (
    UnknownUserError,
    UserAdminService,
    grantable_roles,
    refusal,
)

ADMIN = (RoleName.ADMIN,)
MANAGER = (RoleName.USER_MANAGER,)
QUEUE = (RoleName.QUEUE_MANAGER,)
BOTH = (RoleName.USER_MANAGER, RoleName.QUEUE_MANAGER)
NONE: tuple[RoleName, ...] = ()


@pytest.mark.parametrize(
    ("actor", "target", "expected"),
    [
        (ADMIN, ADMIN, Refusal.ADMIN),
        (ADMIN, MANAGER, None),
        (ADMIN, NONE, None),
        (ADMIN, BOTH, None),
        (MANAGER, ADMIN, Refusal.ADMIN),
        (MANAGER, MANAGER, Refusal.HAS_ROLE),
        (MANAGER, QUEUE, Refusal.HAS_ROLE),
        (MANAGER, NONE, None),
        (QUEUE, NONE, Refusal.HAS_ROLE),
        (BOTH, QUEUE, Refusal.HAS_ROLE),
    ],
)
def test_no_role_manages_its_own_kind_and_nobody_admins(
    actor: tuple[RoleName, ...], target: tuple[RoleName, ...], expected: Optional[Refusal]
) -> None:
    assert refusal(actor, target) == expected


def test_only_admins_grant_a_role_and_never_admin() -> None:
    assert grantable_roles(ADMIN) == [RoleName.USER_MANAGER, RoleName.QUEUE_MANAGER]
    assert grantable_roles(MANAGER) == []
    assert grantable_roles(QUEUE) == []


class FakeUserStore:
    """Only what deleting on the command line needs."""

    def __init__(self, *users: tuple[str, Collection[str]]) -> None:
        self.stored = {
            user_id: StoredUser(user_id, name, [RoleName(role) for role in roles], True, None, datetime(2026, 12, 14, tzinfo=UTC), [], [])
            for user_id, (name, roles) in enumerate(users, start=1)
        }

    def users(self) -> list[StoredUser]:
        return list(self.stored.values())

    def user(self, user_id: int, lock: bool = False) -> Optional[StoredUser]:
        return self.stored.get(user_id)

    def add(self, username: str, password_hash: str, roles: Collection[RoleName]) -> Optional[int]:
        raise NotImplementedError

    def set_roles(self, user_id: int, roles: Collection[RoleName]) -> None:
        raise NotImplementedError

    def set_active(self, user_id: int, active: bool) -> None:
        raise NotImplementedError

    def set_password(self, user_id: int, password_hash: str) -> None:
        raise NotImplementedError

    def unlock(self, user_id: int) -> None:
        raise NotImplementedError

    def remove(self, user_id: int) -> None:
        del self.stored[user_id]


@pytest.mark.parametrize(
    ("users", "last_admin"),
    [
        ((("georg", ADMIN), ("alice", NONE)), True),
        ((("georg", ADMIN), ("mona", (RoleName.ADMIN, RoleName.USER_MANAGER))), False),
        ((("georg", MANAGER),), False),
        ((("georg", NONE), ("mona", ADMIN)), False),
    ],
)
def test_console_deletion_warns_only_for_the_last_admin(users: tuple[tuple[str, Collection[str]], ...], last_admin: bool) -> None:
    deletion = UserAdminService(FakeUserStore(*users)).console_deletion(1)

    assert deletion.user.username == "georg"
    assert deletion.last_admin is last_admin


def test_delete_from_console_deletes_admins_too() -> None:
    store = FakeUserStore(("georg", ADMIN), ("alice", NONE))

    UserAdminService(store).delete_from_console(1)

    assert [user.username for user in store.users()] == ["alice"]


def test_console_methods_report_an_unknown_user() -> None:
    service = UserAdminService(FakeUserStore(("georg", ADMIN)))

    with pytest.raises(UnknownUserError):
        service.console_deletion(2)
    with pytest.raises(UnknownUserError):
        service.delete_from_console(2)
