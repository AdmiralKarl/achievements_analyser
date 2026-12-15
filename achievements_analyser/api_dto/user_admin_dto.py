"""The user management (T14)."""

from datetime import datetime
from typing import Annotated, Optional

from msgspec import Meta, structs

from achievements_analyser.api_dto.api_dto import ApiDto
from achievements_analyser.core.user_enums import Refusal, RoleName


class UserAccount(ApiDto, frozen=True):
    account_id: int
    name: str


class UserGroup(ApiDto, frozen=True):
    group_id: int
    name: str


class StoredUser(ApiDto, frozen=True):
    """A web user as stored."""

    user_id: int
    username: str
    roles: Annotated[list[RoleName], Meta(description="by name")]
    active: bool
    locked_until: Annotated[Optional[datetime], Meta(description="null also once the lock has ended")]
    created_at: datetime
    accounts: Annotated[list[UserAccount], Meta(description="the linked ones, in the order they were linked")]
    groups: Annotated[list[UserGroup], Meta(description="created by the user, deleted with them; by name")]


class ManagedUser(StoredUser, frozen=True):
    """A web user as the logged-in user sees them in the user management."""

    not_manageable: Annotated[Optional[Refusal], Meta(description="null: the logged-in user may manage them")]

    @classmethod
    def of(cls, user: StoredUser, not_manageable: Optional[Refusal]) -> ManagedUser:
        return cls(**structs.asdict(user), not_manageable=not_manageable)


class UserList(ApiDto, frozen=True):
    users: Annotated[list[ManagedUser], Meta(description="by name")]
    grantable_roles: Annotated[list[RoleName], Meta(description="the roles the logged-in user may give")]


class DeletedUser(ApiDto, frozen=True):
    user_id: int
