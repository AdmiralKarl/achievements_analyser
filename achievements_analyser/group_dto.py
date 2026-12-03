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

    @property
    def counted_accounts(self) -> frozenset[int]:
        """The members whose games and unlocks count."""
        return frozenset(member.account_id for member in self.members if member.left_out is None)


@dataclass(slots=True, frozen=True)
class GroupOverview:
    """What the counted members of a group have reached together, over its group games: the games with achievements at
    least two of them own. An achievement is reached together as soon as one of them has it.

    Except for `games` and `owned_by_all`, only the games count in which the unlocks of at least one member are known.
    """

    games: int
    owned_by_all: int
    complemented: int  # games in which no member alone has everything the group has
    unlocked: int
    achievements: int  # of the same games, unlocked or not
    perfect_games: int  # every achievement reached together
    only_together: int  # of those, the games no member completed alone
    not_counted_games: int  # nobody's unlocks were ever fetched (CONVENTIONS.md §12)


@dataclass(slots=True, frozen=True)
class GroupGameMember:
    account_id: int
    unlocked: Optional[int]  # None while the unlocks were never fetched: unknown, not 0


@dataclass(slots=True, frozen=True)
class GroupGame:
    """One group game with the progress of everyone who owns it. Archived achievements count nowhere."""

    app_id: int
    name: Optional[str]  # in the requested language, else English; None only if the database has neither
    name_english: Optional[str]
    header_url: Optional[str]
    achievements: int
    unlocked: Optional[int]  # reached together; None if nobody's unlocks are known
    members: list[GroupGameMember]  # only counted members that own the game
