"""The tracked player accounts and their own statistics. Plain reading without logic, so the views use the repositories
directly (CONVENTIONS.md §4). Not to be confused with web/account.py, the logged-in web user.

The answers not yet described by a DTO (docs/api.md):
    GET /api/accounts/<id>/stats/achievements/open
        most common (by Steam's global percentage) first, paged by the server (an account can have over 10,000).
        games=all: every counted game. per_game=N (1–1000, or all): only a game's N most common. app_id: only this
        game (404 if unknown), per_game does not apply then. Each row also has owners (our public accounts that started
        the game) and have (how many of them have it), for the counter "k of n".
        Answer: {items, total, page, page_size, not_counted_games}.
    GET /api/accounts/<id>/stats/achievements/rarest
        rarest first (order: AchievementListRepository._rarest_order), paged like "open". Each row has unlocked_at
        (null if Steam gave no time), owners and have. hide_dlc=1: without achievements of DLCs.
    GET /api/accounts/<id>/stats/unlocks/recent
        the feed of /api/stats/unlocks/recent (web/stats.py) for this account: same answer, the groups without `account`.
        One of three periods narrows it: year=2026, day=2026-12-01, or week=52&weekday=6 for one weekday (1 = Monday) in
        one of the 52 fixed weeks of every year (UnlockFeedRepository.fixed_week). Several of them, or only half of the
        last one: 400. `undated` does not depend on the period.
    GET /api/accounts/<id>/stats/unlocks/per-day
        {days: [{day, count}], undated, not_counted_games}: unlocks per day in the time zone tz, only days with some.
        The browser computes the calendar, the years and the key figures from it.
    GET /api/accounts/<id>/stats/unlocks/undated
        the unlocks Steam gave no time for, paged, ordered and answered like "rarest"; unlocked_at is always null

A private profile: the lists are empty, every figure null, `total` is 0.
"""

from collections.abc import Callable
from datetime import date
from typing import Any, Final, Optional

from flask import Blueprint, Response, jsonify
from sqlalchemy.orm import Session

from achievements_analyser.database.account_stats_repository import AccountStatsRepository
from achievements_analyser.database.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.percentage_bins import BIN_WIDTH
from achievements_analyser.database.unlock_feed_repository import UnlockFeedRepository
from achievements_analyser.dto.account_stats import AccountInfo, AccountOverview, AccountPercentageHistogram
from achievements_analyser.dto.achievement_list import (
    AccountRarestPage,
    AccountRarestQuery,
    OpenAchievementPage,
    OpenAchievementQuery,
)
from achievements_analyser.dto.unlock_feed import DayRange, UnlockFeedPage, UnlockFeedQuery, UnlockPeriod, WeekdayOfWeek
from achievements_analyser.game_enums import Language
from achievements_analyser.web.achievement_json import listed_achievement_json
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import (
    MAX_ID,
    cap_param,
    choice_param,
    date_param,
    flag_param,
    id_param,
    language_param,
    optional_int_param,
    page_params,
    time_zone_param,
)
from achievements_analyser.web.security import API_PREFIX
from achievements_analyser.web.timestamps import utc_iso
from achievements_analyser.web.unlock_feed_json import day_counts_json, unlock_feed_json

# Of all paged lists
LIST_PAGE_SIZE: Final = 50
LIST_MAX_PAGE_SIZE: Final = 100
# More than any game has achievements; only there to keep the number sane
MAX_PER_GAME: Final = 1000
PRIVATE_OVERVIEW: Final = AccountOverview(
    games=None, completion=None, achievements=None, perfect_games=None, rarest=None, average_rarity=None, last_unlock=None
)


def player_accounts_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("player_accounts", __name__, url_prefix=f"{API_PREFIX}/accounts")

    @blueprint.get("")
    def accounts() -> list[dict[str, Any]]:
        # The whole list: it grows with the accounts someone adds by hand, not with the database (CONVENTIONS.md §12)
        return [info.to_json() for info in AccountStatsRepository(session()).accounts()]

    @blueprint.get("/<int:account_id>")
    def account(account_id: int) -> dict[str, Any]:
        return _account_or_404(AccountStatsRepository(session()), account_id).to_json()

    @blueprint.get("/<int:account_id>/stats/overview")
    def overview(account_id: int) -> dict[str, Any]:
        # Parameters first: an invalid lang answers 400 before the account is looked up
        language = language_param()
        repository = AccountStatsRepository(session())
        summary = _found(repository.summary, account_id)
        if summary.games is None or summary.progress is None:
            return PRIVATE_OVERVIEW.to_json()
        return AccountOverview.of(summary.games, summary.progress, repository.rarity(account_id, language)).to_json()

    @blueprint.get("/<int:account_id>/games")
    def games(account_id: int) -> list[dict[str, Any]]:
        language = language_param()
        repository = AccountStatsRepository(session())
        if not _account_or_404(repository, account_id).is_public:
            return []
        # The whole list: limited by the account's library (CONVENTIONS.md §12, sorting in the browser)
        return [game.to_json() for game in repository.games(account_id, language)]

    @blueprint.get("/<int:account_id>/stats/achievements/open")
    def open_achievements(account_id: int) -> Response:
        language = language_param()
        page, page_size = page_params(LIST_PAGE_SIZE, LIST_MAX_PAGE_SIZE)
        query = OpenAchievementQuery(
            started_only=_started_only_param(),
            per_game=cap_param("per_game", None, MAX_PER_GAME),
            app_id=id_param("app_id"),
            page=page,
            page_size=page_size,
        )
        account = _account_or_404(AccountStatsRepository(session()), account_id)
        _check_game(query.app_id)
        if not account.is_public:
            return _open_page_json(OpenAchievementPage(items=[], total=0, page=page, page_size=page_size, not_counted_games=None))
        return _open_page_json(AchievementListRepository(session()).open_achievements(account_id, language, query))

    @blueprint.get("/<int:account_id>/stats/achievements/rarest")
    def rarest_achievements(account_id: int) -> Response:
        language = language_param()
        page, page_size = page_params(LIST_PAGE_SIZE, LIST_MAX_PAGE_SIZE)
        query = AccountRarestQuery(
            per_game=cap_param("per_game", None, MAX_PER_GAME),
            app_id=id_param("app_id"),
            hide_dlc=flag_param("hide_dlc"),
            rare_only=False,
            undated_only=False,
            page=page,
            page_size=page_size,
        )
        return _account_rarest(account_id, language, query)

    @blueprint.get("/<int:account_id>/stats/achievements/global-percentage-distribution")
    def global_percentage_distribution(account_id: int) -> dict[str, Any]:
        started_only = _started_only_param()
        repository = AccountStatsRepository(session())
        if not _account_or_404(repository, account_id).is_public:
            return AccountPercentageHistogram(bin_width=BIN_WIDTH, unlocked=(), open=()).to_json()
        return repository.global_percentage_distribution(account_id, started_only=started_only).to_json()

    @blueprint.get("/<int:account_id>/stats/unlocks/recent")
    def recent_unlocks(account_id: int) -> Response:
        language = language_param()
        page, page_size = page_params(LIST_PAGE_SIZE, LIST_MAX_PAGE_SIZE)
        feed = UnlockFeedRepository(session())
        query = UnlockFeedQuery(
            members=None,
            account_id=account_id,
            time_zone=time_zone_param(feed.knows_time_zone),
            period=_period_param(),
            app_id=id_param("app_id"),
            rare_only=flag_param("rare"),
            page=page,
            page_size=page_size,
        )
        account = _account_or_404(AccountStatsRepository(session()), account_id)
        _check_game(query.app_id)
        if not account.is_public:
            unknown = UnlockFeedPage(
                groups=[], days=[], total=0, page=page, page_size=page_size, unlocks=None, undated=None, not_counted_games=None
            )
            return unlock_feed_json(unknown, with_account=False)
        return unlock_feed_json(feed.feed(language, query), with_account=False)

    @blueprint.get("/<int:account_id>/stats/unlocks/per-day")
    def unlocks_per_day(account_id: int) -> Response:
        feed = UnlockFeedRepository(session())
        time_zone = time_zone_param(feed.knows_time_zone)
        account = _account_or_404(AccountStatsRepository(session()), account_id)
        if not account.is_public:
            return jsonify(days=[], undated=None, not_counted_games=None)
        result = feed.per_day(account_id, time_zone)
        return jsonify(days=day_counts_json(result.days), undated=result.undated, not_counted_games=result.not_counted_games)

    @blueprint.get("/<int:account_id>/stats/unlocks/undated")
    def undated_unlocks(account_id: int) -> Response:
        language = language_param()
        page, page_size = page_params(LIST_PAGE_SIZE, LIST_MAX_PAGE_SIZE)
        query = AccountRarestQuery(
            per_game=None,
            app_id=id_param("app_id"),
            hide_dlc=False,
            rare_only=flag_param("rare"),
            undated_only=True,
            page=page,
            page_size=page_size,
        )
        return _account_rarest(account_id, language, query)

    def _account_rarest(account_id: int, language: Language, query: AccountRarestQuery) -> Response:
        account = _account_or_404(AccountStatsRepository(session()), account_id)
        _check_game(query.app_id)
        if not account.is_public:
            return _rarest_page_json(
                AccountRarestPage(items=[], total=0, page=query.page, page_size=query.page_size, not_counted_games=None)
            )
        return _rarest_page_json(AchievementListRepository(session()).account_rarest_achievements(account_id, language, query))

    def _check_game(app_id: Optional[int]) -> None:
        if app_id is not None and not AchievementListRepository(session()).game_exists(app_id):
            raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "app_id"})

    return blueprint


def _period_param() -> Optional[UnlockPeriod]:
    """At most one of ?year=, ?day= and ?week=&weekday=; the details of the error name the parameter that is too much."""
    year, day = optional_int_param("year", 1, 9999), date_param("day")
    week, weekday = optional_int_param("week", 1, UnlockFeedRepository.WEEKS), optional_int_param("weekday", 1, 7)
    if (week is None) != (weekday is None):
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "week" if week is None else "weekday"})
    if day is not None and year is not None:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "day"})
    if week is not None and (year is not None or day is not None):
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "week"})
    if year is not None:
        return DayRange(date(year, 1, 1), date(year, 12, 31))
    if day is not None:
        return DayRange(day, day)
    return None if week is None or weekday is None else WeekdayOfWeek(week, weekday)


def _started_only_param() -> bool:
    return choice_param("games", ("started", "all"), "started") == "started"


def _open_page_json(result: OpenAchievementPage) -> Response:
    return jsonify(
        items=[listed_achievement_json(item.achievement) | {"owners": item.owners, "have": item.have} for item in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        not_counted_games=result.not_counted_games,
    )


def _rarest_page_json(result: AccountRarestPage) -> Response:
    return jsonify(
        items=[
            listed_achievement_json(item.achievement)
            | {"unlocked_at": utc_iso(item.unlocked_at), "owners": item.owners, "have": item.have}
            for item in result.items
        ],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        not_counted_games=result.not_counted_games,
    )


def _account_or_404(repository: AccountStatsRepository, account_id: int) -> AccountInfo:
    return _found(repository.account, account_id)


def _found[T](find: Callable[[int], Optional[T]], account_id: int) -> T:
    # A larger id would make the query fail instead of finding nothing
    found = find(account_id) if account_id <= MAX_ID else None
    if found is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return found
