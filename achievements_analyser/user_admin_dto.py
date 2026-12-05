"""Data classes for the user management (T14), from the repository to the web layer (CONVENTIONS.md §4)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Optional


class Refusal(StrEnum):
    """Why the logged-in user may not manage someone."""

    ADMIN = "admin"
    HAS_ROLE = "has_role"


@dataclass(slots=True, frozen=True)
class UserAccount:
    account_id: int
    name: str


@dataclass(slots=True, frozen=True)
class UserGroup:
    group_id: int
    name: str


@dataclass(slots=True, frozen=True)
class StoredUser:
    user_id: int
    username: str
    roles: list[str]  # by name
    active: bool
    locked_until: Optional[datetime]  # None also once the lock has ended
    created_at: datetime
    accounts: list[UserAccount]  # the linked ones, in the order they were linked
    groups: list[UserGroup]  # created by the user, deleted with them; by name


@dataclass(slots=True, frozen=True)
class ManagedUser:
    user: StoredUser
    refusal: Optional[Refusal]  # None: the logged-in user may manage them
