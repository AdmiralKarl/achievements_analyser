"""Groups of player accounts and comparisons."""

from typing import Annotated, ClassVar, Optional

from msgspec import Meta

from achievements_analyser.api_dto.account_stats_dto import AccountCompletion, AccountLabel, LastUnlock, RarestUnlock
from achievements_analyser.api_dto.api_dto import ApiDto
from achievements_analyser.core.account_enums import AccountVisibility


class GroupMember(AccountLabel, frozen=True):
    left_out: Annotated[
        Optional[AccountVisibility],
        Meta(description="null for everyone who counts; only here members are said to be left out, elsewhere they just do not count"),
    ]


class Group(ApiDto, frozen=True):
    """Player accounts looked at together: a stored group, or a comparison that only exists in its address."""

    # With fewer counted members there is no "together", and a game is a group game from this many owners on
    MIN_TOGETHER: ClassVar[int] = 2

    group_id: Annotated[Optional[int], Meta(description="null for a comparison")]
    name: Annotated[Optional[str], Meta(description="null for a comparison")]
    members: Annotated[list[GroupMember], Meta(description="by name")]

    @property
    def counted_accounts(self) -> frozenset[int]:
        """The members whose games and unlocks count."""
        return frozenset(member.account_id for member in self.members if member.left_out is None)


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


class GroupFigures(ApiDto, frozen=True):
    """What the counted members of a group have reached together, over its group games: the games with achievements at
    least two of them own. An achievement is reached together as soon as one of them has it.

    Except for `games`, only the games count in which the unlocks of at least one member are known. Every field is null
    if fewer than two members count.
    """

    games: Optional[GamesTogether]
    completion: Annotated[Optional[AccountCompletion], Meta(description="of the group as if it were one person")]
    achievements: Optional[AchievementsTogether]
    perfect_games: Optional[PerfectGames]
    not_counted_games: Annotated[Optional[int], Meta(description="nobody's unlocks were ever fetched (docs/conventions.md §12)")]

    @classmethod
    def of_figures(
        cls,
        *,
        games: int,
        owned_by_all: int,
        complemented: int,
        average_completion: Optional[float],
        started_games: int,
        average_completion_all: Optional[float],
        unlocked: int,
        achievements: int,
        perfect_games: int,
        only_together: int,
        not_counted_games: int,
    ) -> GroupFigures:
        return cls(
            games=GamesTogether(total=games, owned_by_all=owned_by_all, complemented=complemented),
            completion=AccountCompletion(average=average_completion, started_games=started_games, average_all=average_completion_all),
            achievements=AchievementsTogether(unlocked=unlocked, total=achievements),
            perfect_games=PerfectGames(total=perfect_games, only_together=only_together),
            not_counted_games=not_counted_games,
        )


class GroupRarestUnlock(RarestUnlock, frozen=True):
    """`count` is the number of different achievements, however many members have them."""

    account_ids: Annotated[list[int], Meta(description="the members who have at least one of them, by id")]


class GroupLastUnlock(LastUnlock, frozen=True):
    """The latest unlock of any member, also of an achievement another one already had."""

    account_id: Annotated[int, Meta(description="whose unlock `achievement` is")]


class GroupOverview(GroupFigures, frozen=True):
    """The figures of a group and the most notable unlocks of its counted members in the group games."""

    rarest: Annotated[Optional[GroupRarestUnlock], Meta(description="null without any unlock")]
    last_unlock: Annotated[Optional[GroupLastUnlock], Meta(description="null without an unlock with a known time")]

    @classmethod
    def of(cls, figures: GroupFigures, rarest: Optional[GroupRarestUnlock], last_unlock: Optional[GroupLastUnlock]) -> GroupOverview:
        return cls(
            games=figures.games,
            completion=figures.completion,
            achievements=figures.achievements,
            perfect_games=figures.perfect_games,
            not_counted_games=figures.not_counted_games,
            rarest=rarest,
            last_unlock=last_unlock,
        )


class GroupListEntry(GroupFigures, frozen=True):
    """A stored group in the list of all groups, with its figures."""

    group_id: int
    name: str
    members: Annotated[list[AccountLabel], Meta(description="by name")]

    @classmethod
    def of(cls, group: Group, figures: GroupFigures) -> GroupListEntry:
        if group.group_id is None or group.name is None:
            raise ValueError("a comparison is not in the list of groups")
        return cls(
            group_id=group.group_id,
            name=group.name,
            members=[AccountLabel(member.account_id, member.name, member.avatar_url) for member in group.members],
            games=figures.games,
            completion=figures.completion,
            achievements=figures.achievements,
            perfect_games=figures.perfect_games,
            not_counted_games=figures.not_counted_games,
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
