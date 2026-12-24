"""The tracked player accounts and their own statistics. Mostly plain reading without logic, so the views use the
repositories directly (docs/conventions.md §4). Not to be confused with web/views/me_views.py, the logged-in web user.

A private account: the lists are empty, every figure null, `total` is 0.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any, Final, Optional

from flask import Blueprint
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.account_stats_dto import AccountInfo, AccountOverview, AccountPercentageHistogram
from achievements_analyser.api_dto.achievement_list_dto import (
    AccountRarestPage,
    AccountRarestQuery,
    OpenAchievementPage,
    OpenAchievementQuery,
)
from achievements_analyser.api_dto.unlock_feed_dto import (
    DayRange,
    UnlockFeedPage,
    UnlockFeedQuery,
    UnlockPeriod,
    UnlocksPerDay,
    WeekdayOfWeek,
)
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.queries.percentage_bins import BIN_WIDTH
from achievements_analyser.database.repositories.account_stats_repository import AccountStatsRepository
from achievements_analyser.database.repositories.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.repositories.completion_history_repository import CompletionHistoryRepository
from achievements_analyser.database.repositories.unlock_feed_repository import UnlockFeedRepository
from achievements_analyser.services.completion_history_service import CompletionHistoryService
from achievements_analyser.web.auth.access import is_admin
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
from achievements_analyser.web.paths import API_PREFIX
from achievements_analyser.web.time_zones import TimeZones

# Of all paged lists
LIST_PAGE_SIZE: Final = 50
LIST_MAX_PAGE_SIZE: Final = 100
PRIVATE_OVERVIEW: Final = AccountOverview(
    games=None, completion=None, achievements=None, perfect_games=None, rarest=None, average_rarity=None, last_unlock=None
)


def accounts_blueprint(session: Callable[[], Session], time_zones: TimeZones, uncertain_points: int) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session); `time_zones` is the app's;
    `uncertain_points`: see CompletionHistory."""
    blueprint = Blueprint("accounts", __name__, url_prefix=f"{API_PREFIX}/accounts")

    @blueprint.get("")
    def accounts() -> list[dict[str, Any]]:
        # The whole list: it grows with the accounts someone adds by hand, not with the database (docs/conventions.md §12)
        return [info.to_json() for info in AccountStatsRepository(session()).accounts(is_admin())]

    @blueprint.get("/<int:account_id>")
    def account(account_id: int) -> dict[str, Any]:
        return _account_or_404(AccountStatsRepository(session()), account_id).to_json()

    @blueprint.get("/<int:account_id>/stats/overview")
    def overview(account_id: int) -> dict[str, Any]:
        # Parameters first: an invalid lang answers 400 before the account is looked up
        language = language_param()
        repository = AccountStatsRepository(session())
        summary = _found(lambda found: repository.summary(found, is_admin()), account_id)
        if summary.games is None or summary.progress is None:
            return PRIVATE_OVERVIEW.to_json()
        return AccountOverview.of(summary.games, summary.progress, repository.rarity(account_id, language)).to_json()

    @blueprint.get("/<int:account_id>/games")
    def games(account_id: int) -> list[dict[str, Any]]:
        language = language_param()
        repository = AccountStatsRepository(session())
        if not _shows_data(_account_or_404(repository, account_id)):
            return []
        # The whole list: limited by the account's library (docs/conventions.md §12, sorting in the browser)
        return [game.to_json() for game in repository.games(account_id, language)]

    @blueprint.get("/<int:account_id>/stats/completion/history")
    def completion_history(account_id: int) -> dict[str, Any]:
        language = language_param()
        service = CompletionHistoryService(CompletionHistoryRepository(session()), uncertain_points, datetime.now(UTC).date())
        if not _shows_data(_account_or_404(AccountStatsRepository(session()), account_id)):
            return service.empty().to_json()
        return service.account(account_id, language).to_json()

    @blueprint.get("/<int:account_id>/stats/achievements/open")
    def open_achievements(account_id: int) -> dict[str, Any]:
        language = language_param()
        page, page_size = page_params(LIST_PAGE_SIZE, LIST_MAX_PAGE_SIZE)
        query = OpenAchievementQuery(
            started_only=_started_only_param(),
            per_game=cap_param("per_game", None),
            app_id=id_param("app_id"),
            page=page,
            page_size=page_size,
        )
        account = _account_or_404(AccountStatsRepository(session()), account_id)
        _check_game(query.app_id)
        if not _shows_data(account):
            return OpenAchievementPage(items=[], total=0, page=page, page_size=page_size, not_counted_games=None).to_json()
        return AchievementListRepository(session()).open_achievements(account_id, language, query).to_json()

    @blueprint.get("/<int:account_id>/stats/achievements/rarest")
    def rarest_achievements(account_id: int) -> dict[str, Any]:
        language = language_param()
        page, page_size = page_params(LIST_PAGE_SIZE, LIST_MAX_PAGE_SIZE)
        query = AccountRarestQuery(
            per_game=cap_param("per_game", None),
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
        repository = AccountStatsRepository(session())
        if not _shows_data(_account_or_404(repository, account_id)):
            return AccountPercentageHistogram(bin_width=BIN_WIDTH, unlocked=(), open_started=(), open_all=()).to_json()
        return repository.global_percentage_distribution(account_id).to_json()

    @blueprint.get("/<int:account_id>/stats/unlocks/recent")
    def recent_unlocks(account_id: int) -> dict[str, Any]:
        language = language_param()
        page, page_size = page_params(LIST_PAGE_SIZE, LIST_MAX_PAGE_SIZE)
        feed = UnlockFeedRepository(session())
        query = UnlockFeedQuery(
            members=None,
            account_id=account_id,
            show_hidden=is_admin(),
            time_zone=time_zone_param(time_zones, feed.knows_time_zone),
            period=_period_param(),
            app_id=id_param("app_id"),
            rare_only=flag_param("rare"),
            with_account=False,
            page=page,
            page_size=page_size,
        )
        account = _account_or_404(AccountStatsRepository(session()), account_id)
        _check_game(query.app_id)
        if not _shows_data(account):
            unknown = UnlockFeedPage(
                items=[], days=[], total=0, page=page, page_size=page_size, unlocks=None, undated=None, not_counted_games=None
            )
            return unknown.to_json()
        return feed.feed(language, query).to_json()

    @blueprint.get("/<int:account_id>/stats/unlocks/per-day")
    def unlocks_per_day(account_id: int) -> dict[str, Any]:
        feed = UnlockFeedRepository(session())
        time_zone = time_zone_param(time_zones, feed.knows_time_zone)
        account = _account_or_404(AccountStatsRepository(session()), account_id)
        if not _shows_data(account):
            return UnlocksPerDay(days=[], undated=None, not_counted_games=None).to_json()
        return feed.per_day(account_id, time_zone).to_json()

    @blueprint.get("/<int:account_id>/stats/unlocks/undated")
    def undated_unlocks(account_id: int) -> dict[str, Any]:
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

    def _account_rarest(account_id: int, language: Language, query: AccountRarestQuery) -> dict[str, Any]:
        account = _account_or_404(AccountStatsRepository(session()), account_id)
        _check_game(query.app_id)
        if not _shows_data(account):
            return AccountRarestPage(items=[], total=0, page=query.page, page_size=query.page_size, not_counted_games=None).to_json()
        return AchievementListRepository(session()).account_rarest_achievements(account_id, language, query).to_json()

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


def _shows_data(account: AccountInfo) -> bool:
    return account.data_shown


def _account_or_404(repository: AccountStatsRepository, account_id: int) -> AccountInfo:
    return _found(lambda found: repository.account(found, is_admin()), account_id)


def _found[T](find: Callable[[int], Optional[T]], account_id: int) -> T:
    # A larger id would make the query fail instead of finding nothing
    found = find(account_id) if account_id <= MAX_ID else None
    if found is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return found
