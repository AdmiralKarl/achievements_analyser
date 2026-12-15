"""UnlockFeedRepository (T10) against a real PostgreSQL test container. Needs Docker, except for the fixed weeks."""

from collections.abc import Collection, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Final, Optional

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.account_stats_dto import AccountLabel
from achievements_analyser.api_dto.achievement_list_dto import AccountRarestQuery
from achievements_analyser.api_dto.unlock_feed_dto import (
    DayCount,
    DayRange,
    RareAchievementCount,
    RecentUnlocks,
    UnlockFeedPage,
    UnlockFeedQuery,
    UnlockGroup,
    UnlockPeriod,
    UnlocksSummary,
    WeekdayOfWeek,
)
from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.repositories.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.repositories.unlock_feed_repository import UnlockFeedRepository
from tests.factories import make_achievement, make_game, make_set

FETCHED_AT: Final = datetime(2026, 11, 1, tzinfo=UTC)
BERLIN: Final = "Europe/Berlin"


def _at(month: int, day: int, hour: int = 12, minute: int = 0, *, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def _add_game(session: Session, app_id: int, *percentages: float, archived: tuple[float, ...] = ()) -> None:
    """Achievements a0, a1, ... with the given global percentages; archived ones are x0, ..."""
    achievements = [make_achievement(f"a{index}", global_percent=percent) for index, percent in enumerate(percentages)]
    achievements += [make_achievement(f"x{index}", global_percent=percent, archived=True) for index, percent in enumerate(archived)]
    session.add(make_game(app_id, names={Language.ENGLISH: f"Game {app_id}"}, sets=[make_set(achievements=achievements)]))
    session.flush()


def _add_account(session: Session, name: str, *, is_public: bool = True) -> int:
    account = PlayerAccount(
        platform=Platform.STEAM, external_id=name, name=name, display_name=name, is_public=is_public, game_details_public=is_public, last_fetched_at=FETCHED_AT
    )
    session.add(account)
    session.flush()
    return account.id


def _own(session: Session, account_id: int, app_id: int, unlocks: Mapping[str, Optional[datetime]], *, fetched: bool = True) -> None:
    session.add(
        OwnedGame(
            account_id=account_id,
            app_id=app_id,
            playtime_minutes=1,
            achievements_playtime=1 if fetched else None,
            achievements_fetched_at=FETCHED_AT if fetched else None,
        )
    )
    session.flush()
    session.add_all(UnlockedAchievement(account_id=account_id, app_id=app_id, api_name=name, unlocked_at=at) for name, at in unlocks.items())
    session.flush()


def _feed(
    session: Session,
    account_id: Optional[int] = None,
    *,
    members: Optional[Collection[int]] = None,
    time_zone: str = "UTC",
    period: Optional[UnlockPeriod] = None,
    app_id: Optional[int] = None,
    rare_only: bool = False,
    with_account: bool = True,
    page: int = 1,
    page_size: int = 50,
) -> UnlockFeedPage:
    query = UnlockFeedQuery(
        members=members,
        account_id=account_id,
        time_zone=time_zone,
        period=period,
        app_id=app_id,
        rare_only=rare_only,
        with_account=with_account,
        page=page,
        page_size=page_size,
    )
    return UnlockFeedRepository(session).feed(Language.ENGLISH, query)


def _keys(page: UnlockFeedPage) -> list[tuple[int, int, date, int]]:
    return [(_account(group).account_id, group.app_id, group.day, group.count) for group in page.items]


def _account(group: UnlockGroup) -> AccountLabel:
    assert group.account is not None
    return group.account


# --- The fixed weeks ---


def test_every_date_is_in_exactly_one_fixed_week() -> None:
    weeks = [UnlockFeedRepository.fixed_week(week) for week in range(1, UnlockFeedRepository.WEEKS + 1)]
    days = [date(2024, 1, 1) + timedelta(days=offset) for offset in range(366)]

    assert all(sum(first <= (day.month, day.day) <= last for first, last in weeks) == 1 for day in days)
    assert weeks[0] == ((1, 1), (1, 7))
    # The week with February 29: seven days in a leap year, six in others
    assert weeks[8] == ((2, 26), (3, 3))
    assert weeks[-1] == ((12, 23), (12, 31))


# --- The feed ---


@pytest.mark.db
def test_feed_groups_by_account_game_and_day(session: Session) -> None:
    _add_game(session, 1, 10.0, 0.3, 50.0)
    _add_game(session, 2, 5.0)
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    _own(session, alice, 1, {"a0": _at(5, 1, 10), "a1": _at(5, 1, 12), "a2": _at(5, 2, 9)})
    _own(session, alice, 2, {"a0": _at(5, 1, 11)})
    _own(session, bob, 1, {"a0": _at(5, 1, 12, 30)})

    page = _feed(session)

    assert _keys(page) == [(alice, 1, date(2026, 5, 2), 1), (bob, 1, date(2026, 5, 1), 1), (alice, 1, date(2026, 5, 1), 2), (alice, 2, date(2026, 5, 1), 1)]
    group = page.items[2]
    assert (_account(group).name, group.game_name, group.rarest_percent) == ("alice", "Game 1", 0.3)
    assert (group.first_unlocked_at, group.last_unlocked_at) == (_at(5, 1, 10), _at(5, 1, 12))
    assert [(item.api_name, item.unlocked_at) for item in group.achievements] == [("a1", _at(5, 1, 12)), ("a0", _at(5, 1, 10))]

    assert page.days == [DayCount(date(2026, 5, 2), 1), DayCount(date(2026, 5, 1), 4)]
    assert (page.total, page.unlocks, page.undated, page.not_counted_games) == (4, 5, 0, 0)
    assert _keys(_feed(session, bob)) == [(bob, 1, date(2026, 5, 1), 1)]


@pytest.mark.db
def test_feed_without_account_names_none(session: Session) -> None:
    _add_game(session, 1, 10.0)
    alice = _add_account(session, "alice")
    _own(session, alice, 1, {"a0": _at(5, 1, 10)})

    [group] = _feed(session, alice, with_account=False).items

    assert (group.account, group.count) == (None, 1)


@pytest.mark.db
def test_feed_counts_only_what_is_known_and_public(session: Session) -> None:
    _add_game(session, 1, 10.0, 20.0, archived=(1.0,))
    _add_game(session, 2, 10.0)
    alice = _add_account(session, "alice")
    private = _add_account(session, "private", is_public=False)
    _own(session, alice, 1, {"a0": _at(5, 1), "a1": None, "x0": _at(5, 1)})
    _own(session, alice, 2, {"a0": _at(5, 1)}, fetched=False)
    _own(session, private, 1, {"a0": _at(5, 1), "a1": None})

    page = _feed(session)

    assert _keys(page) == [(alice, 1, date(2026, 5, 1), 1)]
    # The unlock without a time is in no group, but the answer says so
    assert (page.unlocks, page.undated, page.not_counted_games) == (1, 1, 1)
    empty = _feed(session, private)
    assert (empty.items, empty.days, empty.total, empty.unlocks, empty.undated, empty.not_counted_games) == ([], [], 0, 0, 0, 0)


@pytest.mark.db
def test_pages_count_groups_and_tear_none_apart(session: Session) -> None:
    # Five groups of three unlocks, all at the same times: only the ids tell them apart
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    for app_id in (1, 2, 3):
        _add_game(session, app_id, 10.0, 20.0, 30.0)
        _own(session, alice, app_id, {"a0": _at(5, 1, 10), "a1": _at(5, 1, 11), "a2": _at(5, 1, 12)})
    for app_id in (1, 2):
        _own(session, bob, app_id, {"a0": _at(5, 1, 10), "a1": _at(5, 1, 11), "a2": _at(5, 1, 12)})

    pages = [_feed(session, page=number, page_size=2) for number in (1, 2, 3, 4)]

    day = date(2026, 5, 1)
    expected = [(alice, 1, day, 3), (alice, 2, day, 3), (alice, 3, day, 3), (bob, 1, day, 3), (bob, 2, day, 3)]
    assert [key for page in pages for key in _keys(page)] == expected
    assert [len(page.items) for page in pages] == [2, 2, 1, 0]
    assert all(len(group.achievements) == 3 for page in pages for group in page.items)
    assert {(page.total, page.unlocks) for page in pages} == {(5, 15)}
    # The heading of a day counts all of it on every page
    assert [page.days for page in pages] == [[DayCount(day, 15)]] * 3 + [[]]


@pytest.mark.db
def test_a_large_group_names_only_the_latest(session: Session) -> None:
    limit = UnlockFeedRepository.MAX_PER_GROUP
    _add_game(session, 1, *([50.0] * (limit + 5)))
    alice = _add_account(session, "alice")
    start = _at(5, 1, 8)
    _own(session, alice, 1, {f"a{index}": start + timedelta(minutes=index) for index in range(limit + 5)})

    [group] = _feed(session).items

    assert (group.count, len(group.achievements)) == (limit + 5, limit)
    assert [group.achievements[0].api_name, group.achievements[-1].api_name] == [f"a{limit + 4}", "a5"]


@pytest.mark.db
def test_feed_filters_apply_to_the_undated_too(session: Session) -> None:
    _add_game(session, 1, 9.9, 10.0, 1.0, 50.0)
    _add_game(session, 2, 5.0, 60.0)
    alice = _add_account(session, "alice")
    _own(session, alice, 1, {"a0": _at(5, 1), "a1": _at(5, 1), "a2": None, "a3": None})
    _own(session, alice, 2, {"a0": _at(5, 2), "a1": None})

    rare = _feed(session, rare_only=True)
    assert (_keys(rare), rare.days) == (
        [(alice, 2, date(2026, 5, 2), 1), (alice, 1, date(2026, 5, 1), 1)],
        [DayCount(date(2026, 5, 2), 1), DayCount(date(2026, 5, 1), 1)],
    )
    assert (rare.unlocks, rare.undated) == (2, 1)
    game = _feed(session, app_id=1)
    assert (_keys(game), game.unlocks, game.undated) == ([(alice, 1, date(2026, 5, 1), 2)], 2, 2)
    # The period says nothing about unlocks without a time
    nothing = _feed(session, period=DayRange(date(2020, 1, 1), date(2020, 12, 31)))
    assert (nothing.items, nothing.unlocks, nothing.undated) == ([], 0, 3)


# --- Days ---


@pytest.mark.db
def test_a_day_ends_at_midnight_of_the_time_zone(session: Session) -> None:
    _add_game(session, 1, 10.0, 20.0, 30.0)
    alice = _add_account(session, "alice")
    # In Berlin (winter, UTC+1): December 31, 23:59, then January 1, 0:00 and 0:30
    _own(session, alice, 1, {"a0": _at(12, 31, 22, 59), "a1": _at(12, 31, 23, 0), "a2": _at(12, 31, 23, 30)})

    assert _feed(session).days == [DayCount(date(2026, 12, 31), 3)]
    assert _feed(session, time_zone=BERLIN).days == [DayCount(date(2027, 1, 1), 2), DayCount(date(2026, 12, 31), 1)]
    assert _feed(session, time_zone="America/New_York").days == [DayCount(date(2026, 12, 31), 3)]
    # The year follows the time zone too
    year_2027 = DayRange(date(2027, 1, 1), date(2027, 12, 31))
    assert (_feed(session, period=year_2027).unlocks, _feed(session, period=year_2027, time_zone=BERLIN).unlocks) == (0, 2)


@pytest.mark.db
def test_days_around_the_change_to_and_from_summer_time(session: Session) -> None:
    _add_game(session, 1, *([50.0] * 8))
    alice = _add_account(session, "alice")
    _own(
        session,
        alice,
        1,
        {
            # March 29, 2026 has 23 hours in Berlin: from 23:00 UTC the day before to 22:00 UTC
            "a0": _at(3, 28, 22, 59),
            "a1": _at(3, 28, 23, 0),
            "a2": _at(3, 29, 21, 59),
            "a3": _at(3, 29, 22, 0),
            # October 25, 2026 has 25 hours: from 22:00 UTC the day before to 23:00 UTC
            "a4": _at(10, 24, 21, 59),
            "a5": _at(10, 24, 22, 0),
            "a6": _at(10, 25, 22, 59),
            "a7": _at(10, 25, 23, 0),
        },
    )

    expected = [(3, 28, 1), (3, 29, 2), (3, 30, 1), (10, 24, 1), (10, 25, 2), (10, 26, 1)]
    assert UnlockFeedRepository(session).per_day(alice, BERLIN).days == [DayCount(date(2026, month, day), count) for month, day, count in expected]


@pytest.mark.db
def test_per_day_and_the_feed_agree_for_every_field_of_the_calendar(session: Session) -> None:
    """What the calendar shows for a field must be what a click on it lists."""
    _add_game(session, 1, *([50.0] * 120))
    alice = _add_account(session, "alice")
    # Every 11 days and 7 hours over almost four years, with a leap day and times on both sides of midnight
    start = datetime(2023, 1, 1, tzinfo=UTC)
    _own(session, alice, 1, {f"a{index}": start + timedelta(days=11 * index, hours=7 * index) for index in range(120)})

    per_day = UnlockFeedRepository(session).per_day(alice, BERLIN)
    by_field: dict[tuple[int, int], int] = {}
    for entry in per_day.days:
        assert _feed(session, alice, time_zone=BERLIN, period=DayRange(entry.day, entry.day)).unlocks == entry.count
        [week] = [
            week
            for week in range(1, UnlockFeedRepository.WEEKS + 1)
            if (bounds := UnlockFeedRepository.fixed_week(week))[0] <= (entry.day.month, entry.day.day) <= bounds[1]
        ]
        field = (week, entry.day.isoweekday())
        by_field[field] = by_field.get(field, 0) + entry.count

    assert sum(by_field.values()) == 120
    for (week, weekday), count in by_field.items():
        assert _feed(session, alice, time_zone=BERLIN, period=WeekdayOfWeek(week, weekday)).unlocks == count


@pytest.mark.db
def test_fixed_week_finds_christmas_in_every_year(session: Session) -> None:
    _add_game(session, 1, *([50.0] * 5))
    alice = _add_account(session, "alice")
    # Saturdays: December 24, 2022, December 23 and 30, 2023, December 22, 2029 (the week before); a Sunday: December 24, 2023
    _own(
        session,
        alice,
        1,
        {
            "a0": _at(12, 24, year=2022),
            "a1": _at(12, 23, year=2023),
            "a2": _at(12, 30, year=2023),
            "a3": _at(12, 22, year=2029),
            "a4": _at(12, 24, year=2023),
        },
    )

    page = _feed(session, period=WeekdayOfWeek(week=52, weekday=6))

    assert [group.day for group in page.items] == [date(2023, 12, 30), date(2023, 12, 23), date(2022, 12, 24)]


# --- The other answers ---


@pytest.mark.db
def test_per_day(session: Session) -> None:
    _add_game(session, 1, 10.0, 20.0, 30.0, 40.0, archived=(1.0,))
    _add_game(session, 2, 10.0)
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    _own(session, alice, 1, {"a0": _at(5, 2), "a1": _at(5, 1), "a2": _at(5, 2, 20), "a3": None, "x0": _at(5, 1)})
    _own(session, alice, 2, {"a0": _at(5, 1)}, fetched=False)
    _own(session, bob, 1, {"a0": _at(5, 1)})

    result = UnlockFeedRepository(session).per_day(alice, "UTC")

    assert result.days == [DayCount(date(2026, 5, 1), 1), DayCount(date(2026, 5, 2), 2)]
    assert (result.undated, result.not_counted_games) == (1, 1)


@pytest.mark.db
def test_undated_unlocks_as_a_list(session: Session) -> None:
    _add_game(session, 1, 9.0, 2.0, 50.0, 1.0)
    alice = _add_account(session, "alice")
    _own(session, alice, 1, {"a0": None, "a1": None, "a2": None, "a3": _at(5, 1)})

    def listed(rare_only: bool) -> list[str]:
        query = AccountRarestQuery(
            per_game=None, app_id=None, hide_dlc=False, rare_only=rare_only, undated_only=True, page=1, page_size=50
        )
        page = AchievementListRepository(session).account_rarest_achievements(alice, Language.ENGLISH, query)
        assert all(item.unlocked_at is None for item in page.items)
        return [item.api_name for item in page.items]

    assert listed(rare_only=False) == ["a1", "a0", "a2"]
    assert listed(rare_only=True) == ["a1", "a0"]


@pytest.mark.db
def test_summary(session: Session) -> None:
    repository = UnlockFeedRepository(session)
    assert repository.summary() == UnlocksSummary(
        recent=RecentUnlocks(days=30, unlocks=0), rare=RareAchievementCount(below=1, achievements=0), last_fetched_at=None
    )

    _add_game(session, 1, 0.9, 1.0, 0.1, 30.0)
    _add_game(session, 2, 0.5)
    alice, bob = _add_account(session, "alice"), _add_account(session, "bob")
    private = _add_account(session, "private", is_public=False)
    now = datetime.now(UTC)
    _own(session, alice, 1, {"a0": now - timedelta(days=29, hours=20), "a1": now - timedelta(days=30, hours=4), "a2": None})
    _own(session, bob, 1, {"a0": now - timedelta(days=1), "a3": now - timedelta(days=1)})
    _own(session, private, 2, {"a0": now - timedelta(days=1)})

    summary = repository.summary()

    # Recent: a0 of both and a3. Rare: a0 (once, though both have it) and a2, which has no time; 1.0 is not below 1 %
    assert (summary.recent.unlocks, summary.rare.achievements, summary.last_fetched_at) == (3, 2, FETCHED_AT)


@pytest.mark.db
def test_feed_and_summary_of_a_group(session: Session) -> None:
    _add_game(session, 1, 0.5, 30.0)
    alice, bob, carol = (_add_account(session, name) for name in ("alice", "bob", "carol"))
    yesterday = datetime.now(UTC) - timedelta(days=1)
    _own(session, alice, 1, {"a1": yesterday})
    _own(session, bob, 1, {"a1": None})
    _own(session, carol, 1, {"a0": yesterday})

    page = _feed(session, members=[alice, bob])

    assert ([_account(group).account_id for group in page.items], page.total, page.unlocks, page.undated) == ([alice], 1, 1, 1)
    assert _feed(session, carol, members=[alice, bob]).items == []
    assert _feed(session, alice, members=[alice, bob]).items == page.items
    summary = UnlockFeedRepository(session).summary([alice, bob])
    assert (summary.recent.unlocks, summary.rare.achievements, summary.last_fetched_at) == (1, 0, FETCHED_AT)
    assert UnlockFeedRepository(session).summary([]).last_fetched_at is None
