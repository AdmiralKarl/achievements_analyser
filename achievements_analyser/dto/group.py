"""Groups of player accounts and comparisons (T12)."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.dto.base import ApiDto


class LeftOut(StrEnum):
    """Why a member counts in no figure and no list of its group: its unlocks are not visible on the platform."""

    PRIVATE = "private"  # the whole profile
    HIDDEN = "hidden"  # only the game details, see AccountInfo.hides_achievements


class GroupMember(ApiDto, frozen=True):
    account_id: int
    name: Annotated[str, Meta(description="chosen by whoever added the account")]
    display_name: Annotated[str, Meta(description="chosen by the player on the platform")]
    avatar_url: Optional[str]
    last_fetched_at: datetime
    left_out: Annotated[
        Optional[LeftOut],
        Meta(description="null for everyone who counts; only here members are said to be left out, elsewhere they just do not count"),
    ]


class Group(ApiDto, frozen=True):
    """Player accounts looked at together: a stored group, or a comparison that only exists in its address."""

    group_id: Annotated[Optional[int], Meta(description="null for a comparison")]
    name: Annotated[Optional[str], Meta(description="null for a comparison")]
    members: Annotated[list[GroupMember], Meta(description="by name")]

    @property
    def counted_accounts(self) -> frozenset[int]:
        """The members whose games and unlocks count."""
        return frozenset(member.account_id for member in self.members if member.left_out is None)


class DeletedGroup(ApiDto, frozen=True):
    group_id: int


class GamesTogether(ApiDto, frozen=True):
    total: int
    owned_by_all: int
    complemented: Annotated[int, Meta(description="games in which no member alone has everything the group has")]


class AchievementsTogether(ApiDto, frozen=True):
    unlocked: int
    total: Annotated[int, Meta(description="of the same games, unlocked or not")]


class PerfectGames(ApiDto, frozen=True):
    total: Annotated[int, Meta(description="every achievement reached together")]
    only_together: Annotated[int, Meta(description="of those, the games no member completed alone")]


class GroupOverview(ApiDto, frozen=True):
    """What the counted members of a group have reached together, over its group games: the games with achievements at
    least two of them own. An achievement is reached together as soon as one of them has it.

    Except for `games`, only the games count in which the unlocks of at least one member are known. Every field is null
    if fewer than two members count.
    """

    games: Optional[GamesTogether]
    achievements: Optional[AchievementsTogether]
    perfect_games: Optional[PerfectGames]
    not_counted_games: Annotated[Optional[int], Meta(description="nobody's unlocks were ever fetched (CONVENTIONS.md §12)")]

    @classmethod
    def of_figures(
        cls,
        *,
        games: int,
        owned_by_all: int,
        complemented: int,
        unlocked: int,
        achievements: int,
        perfect_games: int,
        only_together: int,
        not_counted_games: int,
    ) -> GroupOverview:
        return cls(
            games=GamesTogether(total=games, owned_by_all=owned_by_all, complemented=complemented),
            achievements=AchievementsTogether(unlocked=unlocked, total=achievements),
            perfect_games=PerfectGames(total=perfect_games, only_together=only_together),
            not_counted_games=not_counted_games,
        )


class GroupListMember(ApiDto, frozen=True):
    account_id: int
    name: str
    avatar_url: Optional[str]


class GroupListEntry(GroupOverview, frozen=True):
    """A stored group in the list of all groups, with the figures of its overview."""

    group_id: int
    name: str
    members: Annotated[list[GroupListMember], Meta(description="by name")]

    @classmethod
    def of(cls, group: Group, overview: GroupOverview) -> GroupListEntry:
        if group.group_id is None or group.name is None:
            raise ValueError("a comparison is not in the list of groups")
        return cls(
            group_id=group.group_id,
            name=group.name,
            members=[GroupListMember(member.account_id, member.name, member.avatar_url) for member in group.members],
            games=overview.games,
            achievements=overview.achievements,
            perfect_games=overview.perfect_games,
            not_counted_games=overview.not_counted_games,
        )


class GroupGameMember(ApiDto, frozen=True):
    account_id: int
    unlocked: Annotated[Optional[int], Meta(description="null while the unlocks were never fetched: unknown, not 0")]


class GroupGame(ApiDto, frozen=True):
    """One group game with the progress of everyone who owns it. Archived achievements count nowhere."""

    app_id: int
    name: Annotated[Optional[str], Meta(description="in the requested language, else English; null only if neither exists")]
    name_english: Optional[str]
    header_url: Optional[str]
    achievements: int
    unlocked: Annotated[Optional[int], Meta(description="reached together; null if nobody's unlocks are known")]
    members: Annotated[list[GroupGameMember], Meta(description="only counted members that own the game")]
