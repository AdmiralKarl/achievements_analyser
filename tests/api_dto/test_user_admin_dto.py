from datetime import UTC, datetime

from achievements_analyser.api_dto.user_admin_dto import ManagedUser, StoredUser, UserAccount, UserGroup
from achievements_analyser.core.user_enums import Refusal, RoleName

USER = StoredUser(
    user_id=1,
    username="alice",
    roles=[RoleName.USER_MANAGER],
    active=True,
    locked_until=None,
    created_at=datetime(2026, 12, 7, 10, 0, tzinfo=UTC),
    accounts=[UserAccount(5, "Alice")],
    groups=[UserGroup(3, "Koop")],
)


def test_a_managed_user_is_the_stored_one_with_the_refusal_beside() -> None:
    assert ManagedUser.of(USER, Refusal.HAS_ROLE).to_json() == USER.to_json() | {"not_manageable": "has_role"}
