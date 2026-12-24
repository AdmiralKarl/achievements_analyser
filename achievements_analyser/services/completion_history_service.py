"""How the completion of accounts and groups developed, day by day.

The platform tells when most achievements were unlocked, but not since when they exist. Rules:
- A game counts from its first unlock on, as in the average completion of the platform.
- An achievement counts from the day it was added, but at the latest from its first unlock by any account and from the day
  it was first seen. Of unknown age, it counts from the release of the game, or from the first unlock in the game if that
  was earlier or the release is unknown.
- An unlock without a time counts from the first one with a time in the same game, without such a one from the first in
  all games, but never before the achievement existed.
- A group is looked at as if it were one person: the earliest unlock of an achievement counts.
"""

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import accumulate
from typing import Optional, Protocol

from achievements_analyser.api_dto.completion_history_dto import (
    AddedAchievements,
    CompletionGame,
    CompletionHistory,
    CompletionLine,
    GameSteps,
)
from achievements_analyser.api_dto.group_dto import Group
from achievements_analyser.core.game_enums import Language
from achievements_analyser.core.unlock_dates_dto import GameDates, Unlock


class CompletionHistoryStore(Protocol):
    """What CompletionHistoryService needs from the database."""

    def games(self, account_ids: Collection[int], language: Language, min_owners: int) -> Sequence[GameDates]:
        """The games at least `min_owners` of the accounts own and one of them has a counted unlock in, by app id."""
        ...

    def not_counted_games(self, account_ids: Collection[int], min_owners: int) -> int:
        """The games with achievements at least `min_owners` of the accounts own, but nobody's unlocks were ever fetched."""
        ...


@dataclass(slots=True, frozen=True)
class _Availability:
    """Since when the achievements of a game exist, by api_name: the best guess, and since when they surely do."""

    counted: Mapping[str, date]
    certain: Mapping[str, date]


class CompletionHistoryService:
    def __init__(self, store: CompletionHistoryStore, uncertain_points: int, today: date) -> None:
        """`uncertain_points` is only passed on in the answer; `today`: in UTC."""
        self._store = store
        self._uncertain_points = uncertain_points
        self._today = today

    def empty(self) -> CompletionHistory:
        """For an account whose data is not shown."""
        return CompletionHistory(uncertain_points=self._uncertain_points, games=[], lines=[], not_counted_games=None)

    def account(self, account_id: int, language: Language) -> CompletionHistory:
        return self._history([account_id], language, min_owners=1, together=False)

    def group(self, account_ids: Collection[int], language: Language) -> CompletionHistory:
        """Only over the games at least two of the accounts own."""
        if len(account_ids) < Group.MIN_TOGETHER:
            return self.empty()
        return self._history(sorted(account_ids), language, min_owners=Group.MIN_TOGETHER, together=True)

    def _history(self, account_ids: Sequence[int], language: Language, min_owners: int, together: bool) -> CompletionHistory:
        games = [(game, self._availability(game)) for game in self._store.games(account_ids, language, min_owners)]
        lines = [
            self._line(account_id, [(game.app_id, dates, game.unlocks.get(account_id, {})) for game, dates in games])
            for account_id in account_ids
        ]
        if together:
            lines.append(self._line(None, [(game.app_id, dates, self._as_one(game.unlocks.values())) for game, dates in games]))
        return CompletionHistory(
            uncertain_points=self._uncertain_points,
            games=[self._game(game, dates) for game, dates in games],
            lines=lines,
            not_counted_games=self._store.not_counted_games(account_ids, min_owners),
        )

    def _availability(self, game: GameDates) -> _Availability:
        release = self._earliest(
            day for achievement in game.achievements for day in (achievement.sources.game_release, achievement.sources.first_unlock)
        )
        counted: dict[str, date] = {}
        certain: dict[str, date] = {}
        for achievement in game.achievements:
            sources, observed = achievement.sources, achievement.observed or self._today
            # What the first unlock and the first sight prove, whatever the dates say
            proven = min(sources.first_unlock or observed, observed)
            if sources.undated:
                counted[achievement.api_name] = min(release or date.min, proven)
                certain[achievement.api_name] = proven
            else:
                known = proven if sources.best is None else min(sources.best[0], proven)
                counted[achievement.api_name] = certain[achievement.api_name] = known
        return _Availability(counted, certain)

    @staticmethod
    def _game(game: GameDates, dates: _Availability) -> CompletionGame:
        added = {
            (dates.counted[achievement.api_name], achievement.added_by)
            for achievement in game.achievements
            if achievement.added_by is not None and not achievement.sources.undated
        }
        return CompletionGame(
            app_id=game.app_id,
            name=game.name,
            undated_achievements=sum(achievement.sources.undated for achievement in game.achievements),
            undated_unlocks=sum(unlock.day is None for unlocks in game.unlocks.values() for unlock in unlocks.values()),
            added=[AddedAchievements(day, name) for day, name in sorted(added)],
        )

    @classmethod
    def _line(cls, account_id: Optional[int], games: Iterable[tuple[int, _Availability, Mapping[str, Unlock]]]) -> CompletionLine:
        started = [(app_id, dates, unlocks) for app_id, dates, unlocks in games if unlocks]
        first = cls._earliest(unlock.day for _, _, unlocks in started for unlock in unlocks.values())
        return CompletionLine(
            account_id=account_id,
            unlocks=sum(len(unlocks) for _, _, unlocks in started),
            games=[] if first is None else [cls._steps(app_id, dates, unlocks, first) for app_id, dates, unlocks in started],
        )

    @classmethod
    def _steps(cls, app_id: int, dates: _Availability, unlocks: Mapping[str, Unlock], history_start: date) -> GameSteps:
        """The counts of a game with at least one unlock, for the holder of these unlocks."""
        first = cls._earliest(unlock.day for unlock in unlocks.values()) or history_start
        unlock_days = {api_name: unlock.day or max(first, dates.counted[api_name]) for api_name, unlock in unlocks.items()}
        start = min(unlock_days.values())

        unlocked, unlocked_at_least, unlocked_at_most = Counter[date](), Counter[date](), Counter[date]()
        certain = dict(dates.certain)
        for api_name, unlock in unlocks.items():
            day = earliest = latest = unlock_days[api_name]
            if unlock.undated_by is not None:
                earliest = max(start, dates.counted[api_name])
                latest = unlock.day or max(day, unlock.undated_by)
            unlocked[day] += 1
            unlocked_at_least[latest] += 1
            unlocked_at_most[earliest] += 1
            # If it was unlocked that early, it existed: never more than 100 %
            certain[api_name] = min(certain[api_name], earliest)
        achievements = Counter(max(day, start) for day in dates.counted.values())
        achievements_at_least = Counter(max(day, start) for day in certain.values())

        days = sorted(unlocked.keys() | unlocked_at_least.keys() | unlocked_at_most.keys() | achievements.keys() | achievements_at_least.keys())

        def by_day(changes: Counter[date]) -> list[int]:
            return list(accumulate(changes[day] for day in days))

        return GameSteps(
            app_id=app_id,
            days=days,
            unlocked=by_day(unlocked),
            unlocked_at_least=by_day(unlocked_at_least),
            unlocked_at_most=by_day(unlocked_at_most),
            achievements=by_day(achievements),
            achievements_at_least=by_day(achievements_at_least),
        )

    @classmethod
    def _as_one(cls, accounts: Iterable[Mapping[str, Unlock]]) -> dict[str, Unlock]:
        """The unlocks of several accounts as those of one person."""
        merged: dict[str, Unlock] = {}
        for unlocks in accounts:
            for api_name, unlock in unlocks.items():
                known = merged.get(api_name)
                merged[api_name] = unlock if known is None else Unlock(
                    day=cls._earliest((known.day, unlock.day)), undated_by=cls._earliest((known.undated_by, unlock.undated_by))
                )
        return merged

    @staticmethod
    def _earliest(days: Iterable[Optional[date]]) -> Optional[date]:
        return min((day for day in days if day is not None), default=None)
