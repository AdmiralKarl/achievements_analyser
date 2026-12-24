"""CompletionHistoryService with a fake database (no Docker needed)."""

import random
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Final, Optional

import pytest

from achievements_analyser.api_dto.completion_history_dto import AddedAchievements, CompletionHistory, CompletionLine
from achievements_analyser.core.available_since_dto import AvailableSinceSources
from achievements_analyser.core.game_enums import Language
from achievements_analyser.core.unlock_dates_dto import AchievementDates, GameDates, Unlock
from achievements_analyser.services.completion_history_service import CompletionHistoryService

ALICE, BERND, CAROL = 1, 2, 3
APP, OTHER_APP = 10, 20

RELEASE: Final = date(2015, 1, 1)
START: Final = date(2016, 1, 1)
OBSERVED: Final = date(2026, 12, 15)
FETCHED: Final = date(2026, 12, 20)
TODAY: Final = date(2026, 12, 23)
UNCERTAIN_POINTS: Final = 5


def _day(offset: int) -> date:
    return START + timedelta(days=offset)


@dataclass
class Game:
    """A game under construction: `achievements` of the same kind, then what the tests add."""

    app_id: int = APP
    release: Optional[date] = RELEASE
    achievements: list[AchievementDates] = field(default_factory=list[AchievementDates])
    unlocks: dict[int, dict[str, Unlock]] = field(default_factory=dict[int, dict[str, Unlock]])

    def add(
        self,
        count: int,
        *,
        entered: Optional[date] = None,
        dlc: Optional[date] = None,
        first_seen: Optional[date] = None,
        observed: Optional[date] = OBSERVED,
        added_by: Optional[str] = None,
    ) -> list[str]:
        """Their names, to unlock them."""
        names = [f"A{len(self.achievements) + number}" for number in range(count)]
        self.achievements += [
            AchievementDates(name, AvailableSinceSources(entered, dlc, first_seen, self.release, None), observed, added_by) for name in names
        ]
        return names

    def unlock(self, account_id: int, names: Collection[str], day: Optional[date]) -> None:
        """`day`: None if the platform gave no time."""
        unlock = Unlock(day, FETCHED if day is None else None)
        self.unlocks.setdefault(account_id, {}).update(dict.fromkeys(names, unlock))

    def dates(self) -> GameDates:
        """As the database delivers it: with the first unlock of all accounts at every achievement."""

        def first_unlock(name: str) -> Optional[date]:
            days = [unlocks[name].day for unlocks in self.unlocks.values() if name in unlocks]
            return min((day for day in days if day is not None), default=None)

        achievements = [
            replace(achievement, sources=replace(achievement.sources, first_unlock=first_unlock(achievement.api_name)))
            for achievement in self.achievements
        ]
        return GameDates(self.app_id, f"Game {self.app_id}", achievements, self.unlocks)


class FakeCompletionHistoryStore:
    """Every account with an unlock owns the game."""

    def __init__(self, games: Sequence[Game]) -> None:
        self._games = games

    def games(self, account_ids: Collection[int], language: Language, min_owners: int) -> Sequence[GameDates]:
        assert language is Language.GERMAN
        return [
            replace(dates, unlocks={account_id: unlocks for account_id, unlocks in dates.unlocks.items() if account_id in account_ids})
            for dates in (game.dates() for game in self._games)
            if len(dates.unlocks.keys() & set(account_ids)) >= min_owners
        ]

    def not_counted_games(self, account_ids: Collection[int], min_owners: int) -> int:
        return len(account_ids) * 10 + min_owners


def _service(*games: Game) -> CompletionHistoryService:
    return CompletionHistoryService(FakeCompletionHistoryStore(games), UNCERTAIN_POINTS, TODAY)


def _account(*games: Game, account_id: int = ALICE) -> CompletionLine:
    (line,) = _service(*games).account(account_id, Language.GERMAN).lines
    return line


def _group(*games: Game, account_ids: Collection[int] = (ALICE, BERND)) -> CompletionHistory:
    return _service(*games).group(account_ids, Language.GERMAN)


@dataclass(frozen=True)
class Counts:
    unlocked: int
    achievements: int
    unlocked_at_least: int
    unlocked_at_most: int
    achievements_at_least: int


def _counts(line: CompletionLine, app_id: int = APP) -> dict[date, Counts]:
    (game,) = [game for game in line.games if game.app_id == app_id]
    rows = zip(
        game.unlocked, game.achievements, game.unlocked_at_least, game.unlocked_at_most, game.achievements_at_least, strict=True
    )
    return {day: Counts(*row) for day, row in zip(game.days, rows, strict=True)}


def _shown(line: CompletionLine, app_id: int = APP) -> dict[date, tuple[int, int]]:
    """Unlocked and existing achievements on the days one of the two changes."""
    shown: dict[date, tuple[int, int]] = {}
    for day, counts in _counts(line, app_id).items():
        pair = (counts.unlocked, counts.achievements)
        if not shown or pair != list(shown.values())[-1]:
            shown[day] = pair
    return shown


def test_counts_from_the_first_unlock_on() -> None:
    game = Game()
    names = game.add(4, entered=RELEASE)
    game.unlock(ALICE, names[:2], _day(0))
    game.unlock(ALICE, names[2:3], _day(5))

    assert _counts(_account(game)) == {_day(0): Counts(2, 4, 2, 2, 4), _day(5): Counts(3, 4, 3, 3, 4)}


def test_new_achievements_lower_the_completion() -> None:
    game = Game()
    game.unlock(ALICE, game.add(40, entered=RELEASE), _day(0))
    game.add(10, entered=_day(100), added_by="1.6")

    history = _service(game).account(ALICE, Language.GERMAN)

    assert _shown(history.lines[0]) == {_day(0): (40, 40), _day(100): (40, 50)}  # 80 %
    assert history.games[0].added == [AddedAchievements(_day(100), "1.6")]


def test_every_known_date_is_certain() -> None:
    game = Game()
    game.unlock(ALICE, game.add(1, entered=RELEASE), _day(0))
    game.add(1, entered=_day(10))
    game.add(1, dlc=_day(20))
    game.add(1, first_seen=_day(30))

    assert _counts(_account(game)) == {
        _day(0): Counts(1, 1, 1, 1, 1),
        _day(10): Counts(1, 2, 1, 1, 2),
        _day(20): Counts(1, 3, 1, 1, 3),
        _day(30): Counts(1, 4, 1, 1, 4),
    }


def test_an_unlock_of_any_account_corrects_an_entered_date() -> None:
    game = Game()
    game.unlock(ALICE, game.add(1, entered=RELEASE), _day(0))
    game.unlock(BERND, game.add(1, entered=_day(100)), _day(50))

    assert _shown(_account(game)) == {_day(0): (1, 1), _day(50): (1, 2)}


def test_achievements_of_unknown_age_may_have_come_until_they_were_seen() -> None:
    game = Game()
    names = game.add(4)
    game.unlock(ALICE, names[:1], _day(0))
    # Proves the second one before we saw it
    game.unlock(BERND, names[1:2], _day(30))

    assert _counts(_account(game)) == {
        _day(0): Counts(1, 4, 1, 1, 1),
        _day(30): Counts(1, 4, 1, 1, 2),
        OBSERVED: Counts(1, 4, 1, 1, 4),
    }


def test_the_first_unlock_replaces_a_release_date_after_it() -> None:
    """Paladins: 29 of 58 achievements were unlocked before the release date of the store."""
    game = Game(release=_day(500))
    names = game.add(58)
    for number, name in enumerate(names[:29]):
        game.unlock(ALICE, [name], _day(number))

    line = _account(game)

    assert _shown(line) == {_day(number): (number + 1, 58) for number in range(29)}
    assert _counts(line)[_day(28)].achievements_at_least == 29


def test_without_a_release_date_the_first_unlock_of_any_account_replaces_it() -> None:
    game = Game(release=None)
    names = game.add(10)
    game.unlock(BERND, names[:1], _day(0))
    game.unlock(ALICE, names[1:2], _day(10))

    assert _shown(_account(game)) == {_day(10): (1, 10)}
    assert _shown(_account(game, account_id=BERND)) == {_day(0): (1, 10)}


def test_a_wrong_release_date_does_not_move_the_known_dates() -> None:
    game = Game(release=_day(500))
    game.unlock(ALICE, game.add(1), _day(0))
    game.add(1, entered=_day(20))
    game.add(1, dlc=_day(30))
    game.add(1, first_seen=_day(40))

    assert _shown(_account(game)) == {_day(0): (1, 1), _day(20): (1, 2), _day(30): (1, 3), _day(40): (1, 4)}


def test_an_achievement_counts_at_the_latest_since_it_was_seen() -> None:
    """The platform has the achievements of a DLC before its release, and the profile counts them already."""
    game = Game()
    game.unlock(ALICE, game.add(1, entered=RELEASE), _day(0))
    game.add(1, dlc=TODAY + timedelta(days=30))
    game.add(1, entered=TODAY, observed=_day(10))

    assert _shown(_account(game)) == {_day(0): (1, 1), _day(10): (1, 2), OBSERVED: (1, 3)}


def test_an_achievement_never_seen_counts_at_the_latest_today() -> None:
    game = Game()
    game.unlock(ALICE, game.add(1, entered=RELEASE), _day(0))
    game.add(1, dlc=TODAY + timedelta(days=30), observed=None)
    game.add(1, observed=None)

    assert _counts(_account(game)) == {_day(0): Counts(1, 2, 1, 1, 1), TODAY: Counts(1, 3, 1, 1, 3)}


def test_an_unlock_without_a_time_counts_from_the_first_known_one_in_the_game() -> None:
    """Europa Universalis IV: exactly one of many."""
    game = Game()
    names = game.add(100, entered=RELEASE)
    game.unlock(ALICE, names[:10], _day(0))
    game.unlock(ALICE, names[10:20], _day(50))
    game.unlock(ALICE, names[20:21], None)

    history = _service(game).account(ALICE, Language.GERMAN)

    assert _counts(history.lines[0]) == {
        _day(0): Counts(11, 100, 10, 11, 100),
        _day(50): Counts(21, 100, 20, 21, 100),
        FETCHED: Counts(21, 100, 21, 21, 100),
    }
    assert history.games[0].undated_unlocks == 1


def test_an_unlock_without_a_time_does_not_count_before_the_achievement_existed() -> None:
    game = Game()
    game.unlock(ALICE, game.add(1, entered=RELEASE), _day(0))
    game.unlock(ALICE, game.add(1, entered=_day(100)), None)

    assert _shown(_account(game)) == {_day(0): (1, 1), _day(100): (2, 2)}


def test_a_game_without_any_time_counts_from_the_start_of_the_history() -> None:
    dated, undated, later = Game(), Game(OTHER_APP), Game(30, release=_day(200))
    dated.unlock(ALICE, dated.add(1, entered=RELEASE), _day(0))
    undated.unlock(ALICE, undated.add(4, entered=RELEASE)[:3], None)
    # Was not out yet when the history starts
    later.unlock(ALICE, later.add(2, entered=_day(200))[:1], None)

    line = _account(dated, undated, later)

    assert _counts(line, OTHER_APP) == {_day(0): Counts(3, 4, 0, 3, 4), FETCHED: Counts(3, 4, 3, 3, 4)}
    assert _shown(line, 30) == {_day(200): (1, 2)}


def test_an_account_without_any_time_has_no_history() -> None:
    game = Game()
    game.unlock(ALICE, game.add(4)[:3], None)

    history = _service(game).account(ALICE, Language.GERMAN)

    assert history.lines == [CompletionLine(account_id=ALICE, unlocks=3, games=[])]
    assert (history.games[0].undated_unlocks, history.games[0].undated_achievements) == (3, 4)


def test_only_dated_achievements_have_a_name_for_what_added_them() -> None:
    game = Game()
    game.unlock(ALICE, game.add(1, entered=_day(0), added_by="1.0"), _day(0))
    game.add(2, dlc=_day(9), added_by="DLC")
    game.add(1, entered=_day(9), added_by="1.1")
    game.add(1, entered=_day(5))
    game.add(1, added_by="DLC without a date")

    (shown,) = _service(game).account(ALICE, Language.GERMAN).games

    assert shown.added == [AddedAchievements(_day(0), "1.0"), AddedAchievements(_day(9), "1.1"), AddedAchievements(_day(9), "DLC")]
    assert shown.undated_achievements == 1


def test_the_answer_names_the_limit_and_the_games_left_out() -> None:
    history = _service().account(ALICE, Language.GERMAN)

    assert history == CompletionHistory(UNCERTAIN_POINTS, [], [CompletionLine(ALICE, 0, [])], not_counted_games=11)


def test_a_group_has_a_line_per_account_and_one_for_all_as_one_person() -> None:
    game = Game()
    names = game.add(4, entered=RELEASE)
    game.unlock(BERND, names[:2], _day(0))
    game.unlock(ALICE, names[1:3], _day(10))

    history = _group(game)

    assert [(line.account_id, line.unlocks) for line in history.lines] == [(ALICE, 2), (BERND, 2), (None, 3)]
    assert [_shown(line) for line in history.lines] == [
        {_day(10): (2, 4)},
        {_day(0): (2, 4)},
        {_day(0): (2, 4), _day(10): (3, 4)},
    ]
    assert history.not_counted_games == 22


def test_a_group_counts_only_its_shared_games() -> None:
    shared, alone = Game(), Game(OTHER_APP)
    names = shared.add(2, entered=RELEASE)
    shared.unlock(ALICE, names, _day(0))
    shared.unlock(BERND, names, _day(1))
    alone.unlock(ALICE, alone.add(2, entered=RELEASE), _day(0))

    history = _group(shared, alone)

    assert [game.app_id for game in history.games] == [APP]
    assert all([game.app_id for game in line.games] == [APP] for line in history.lines)


def test_in_a_group_a_known_time_comes_first_but_an_unlock_without_one_may_be_earlier() -> None:
    game = Game()
    names = game.add(4, entered=RELEASE)
    game.unlock(ALICE, names[:1], _day(0))
    game.unlock(ALICE, names[1:2], _day(100))
    game.unlock(BERND, names[1:3], None)

    alice, bernd, group = _group(game).lines

    assert _shown(alice) == {_day(0): (1, 4), _day(100): (2, 4)}
    assert bernd.games == []
    assert _counts(group) == {
        _day(0): Counts(2, 4, 1, 3, 4),
        _day(100): Counts(3, 4, 2, 3, 4),
        FETCHED: Counts(3, 4, 3, 3, 4),
    }


def test_no_history_for_fewer_than_two_accounts() -> None:
    game = Game()
    game.unlock(ALICE, game.add(1), _day(0))

    assert _group(game, account_ids=[ALICE]) == CompletionHistory(UNCERTAIN_POINTS, [], [], not_counted_games=None)
    assert _service(game).empty() == CompletionHistory(UNCERTAIN_POINTS, [], [], not_counted_games=None)


def _random_games(rng: random.Random) -> list[Game]:
    def maybe(day_range: int) -> Optional[date]:
        return _day(rng.randrange(-100, day_range)) if rng.random() < 0.5 else None

    games: list[Game] = []
    for app_id in range(1, 6):
        game = Game(app_id, release=maybe(400))
        for _ in range(rng.randrange(1, 12)):
            names = game.add(1, entered=maybe(400), dlc=maybe(400), first_seen=maybe(400), observed=maybe(500))
            for account_id in (ALICE, BERND, CAROL):
                if rng.random() < 0.5:
                    game.unlock(account_id, names, maybe(400))
        games.append(game)
    return games


@pytest.mark.parametrize("seed", range(200))
def test_the_limits_hold_for_any_dates(seed: int) -> None:
    games = _random_games(random.Random(seed))
    totals: Mapping[int, int] = {game.app_id: len(game.achievements) for game in games}

    for line in _group(*games, account_ids=(ALICE, BERND, CAROL)).lines:
        for steps in line.games:
            assert steps.days == sorted(set(steps.days))
            assert steps.unlocked[0] > 0
            for counts in _counts(line, steps.app_id).values():
                assert counts.unlocked_at_least <= counts.unlocked <= counts.unlocked_at_most
                assert counts.unlocked_at_most <= counts.achievements_at_least <= counts.achievements
            # In the end nothing is estimated any more, and the counts are those of the profile
            last = list(_counts(line, steps.app_id).values())[-1]
            assert last.unlocked == last.unlocked_at_least == last.unlocked_at_most
            assert last.achievements == last.achievements_at_least == totals[steps.app_id]
            assert steps.days[-1] <= TODAY
        if line.games:
            assert sum(steps.unlocked[-1] for steps in line.games) == line.unlocks
