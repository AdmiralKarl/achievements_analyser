"""How the completion of accounts and groups developed. All dates are days in UTC.

The answer holds the counts per game; the frontend turns them into rates. The completion on a day is the average of
`unlocked` / `achievements` over the games started by then, as in AccountCompletion.

Archived achievements and games whose unlocks were never fetched count nowhere (docs/conventions.md §12). Names are in
the requested language, else English; null only if the database has neither.
"""

from datetime import date
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.api_dto.api_dto import ApiDto


class GameSteps(ApiDto, frozen=True):
    """The counts of one game on every day one of them changed, from the first unlock on; each holds until the next day.

    One list per count instead of one object per day, which would be four times as large. All have the length of `days`.
    """

    app_id: int
    days: Annotated[list[date], Meta(description="the earliest first")]
    unlocked: Annotated[
        list[int], Meta(description="an unlock without a time counts from the first one with a time in the same game, else of all games")
    ]
    unlocked_at_least: Annotated[list[int], Meta(description="without the unlocks that may have come later")]
    unlocked_at_most: Annotated[list[int], Meta(description="with the unlocks that may have come earlier")]
    achievements: Annotated[list[int], Meta(description="that existed by then, as far as it is known")]
    achievements_at_least: Annotated[list[int], Meta(description="without those of unknown age that may have come later")]


class CompletionLine(ApiDto, frozen=True):
    """One account, or a group as if it were one person."""

    account_id: Annotated[Optional[int], Meta(description="null for the group")]
    unlocks: Annotated[int, Meta(description="in `games` of CompletionHistory, with and without a time")]
    games: Annotated[list[GameSteps], Meta(description="empty if no unlock has a time: there is no history then")]


class AddedAchievements(ApiDto, frozen=True):
    """What added achievements to a game, for the days in GameSteps on which their number grows."""

    day: date
    name: Annotated[str, Meta(description="of the update or the DLC")]


class CompletionGame(ApiDto, frozen=True):
    app_id: int
    name: Optional[str]
    undated_achievements: Annotated[int, Meta(description="nothing tells their age, they count from the game's release")]
    undated_unlocks: Annotated[int, Meta(description="unlocks without a time, of all accounts in the answer")]
    added: Annotated[list[AddedAchievements], Meta(description="the earliest first")]


class CompletionHistory(ApiDto, frozen=True):
    """Of a private account and of a group with fewer than two counted members the lists are empty."""

    uncertain_points: Annotated[
        int, Meta(description="[web] progress_uncertain_points: a completion that may be off by more counts as uncertain")
    ]
    games: Annotated[list[CompletionGame], Meta(description="every started game, by app id")]
    lines: Annotated[list[CompletionLine], Meta(description="the accounts by id, then the group")]
    not_counted_games: Annotated[Optional[int], Meta(description="unlocks never fetched (docs/conventions.md §12); null without lines")]
