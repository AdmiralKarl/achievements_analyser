"""Who may manage whom (user_admin.py). The endpoints are tested in tests/web/test_admin_users.py."""

from typing import Optional

import pytest

from achievements_analyser.database.user_models import RoleName
from achievements_analyser.user_admin import grantable_roles, refusal
from achievements_analyser.user_admin_dto import Refusal

ADMIN = (RoleName.ADMIN,)
MANAGER = (RoleName.USER_MANAGER,)
NONE: tuple[RoleName, ...] = ()


@pytest.mark.parametrize(
    ("actor", "target", "expected"),
    [
        (ADMIN, ADMIN, Refusal.ADMIN),
        (ADMIN, MANAGER, None),
        (ADMIN, NONE, None),
        (MANAGER, ADMIN, Refusal.ADMIN),
        (MANAGER, MANAGER, Refusal.HAS_ROLE),
        (MANAGER, NONE, None),
    ],
)
def test_no_role_manages_its_own_kind_and_nobody_admins(
    actor: tuple[RoleName, ...], target: tuple[RoleName, ...], expected: Optional[Refusal]
) -> None:
    assert refusal(actor, target) == expected


def test_only_admins_grant_a_role_and_never_admin() -> None:
    assert grantable_roles(ADMIN) == [RoleName.USER_MANAGER]
    assert grantable_roles(MANAGER) == []
