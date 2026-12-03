"""Data classes for groups of player accounts, from the repository to the web layer (CONVENTIONS.md §4)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Optional


class LeftOut(StrEnum):
    """Why a member counts in no figure and no list of its group: its unlocks are not visible on the platform."""

    PRIVATE = "private"  # the whole profile
    HIDDEN = "hidden"  # only the game details, see AccountInfo.hides_achievements


@dataclass(slots=True, frozen=True)
class GroupMember:
    account_id: int
    name: str  # chosen by whoever added the account
    display_name: str  # chosen by the player on the platform
    avatar_url: Optional[str]
    last_fetched_at: datetime
    left_out: Optional[LeftOut]  # None: the member counts


@dataclass(slots=True, frozen=True)
class Group:
    """Player accounts looked at together: a stored group, or a comparison that only exists in its address."""

    group_id: Optional[int]  # None for a comparison
    name: Optional[str]  # None for a comparison
    members: list[GroupMember]  # by name
