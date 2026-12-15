"""Statistics over the database. Plain reading without logic, so the views use the repositories directly
(docs/conventions.md §4).

?account=<id> only changes which games are counted. With ?group=<id> or ?members=7,8 (web/group_param.py) "our
accounts" are only the members of this group or comparison, in every respect.
"""

from collections.abc import Callable
from typing import Any, Final, Optional

from flask import Blueprint
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.account_stats_dto import AccountFigures
from achievements_analyser.api_dto.achievement_list_dto import MissedAchievementQuery, RarestAchievementQuery
from achievements_analyser.api_dto.unlock_feed_dto import UnlockFeedQuery
from achievements_analyser.database.repositories.account_stats_repository import AccountStatsRepository
from achievements_analyser.database.repositories.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.repositories.stats_repository import StatsRepository
from achievements_analyser.database.repositories.unlock_feed_repository import UnlockFeedRepository
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.group_param import members_param
from achievements_analyser.web.params import (
    cap_param,
    flag_param,
    game_filter_param,
    id_param,
    language_param,
    limit_param,
    page_params,
    time_zone_param,
)
from achievements_analyser.web.paths import API_PREFIX
from achievements_analyser.web.time_zones import TimeZones

# Defaults of the top lists "missed" and "rarest"
TOP_PER_GAME: Final = 3
TOP_PER_PLAYER: Final = 10
TOP_LIMIT: Final = 100
TOP_MAX_LIMIT: Final = 200
# Groups per page of the feed
FEED_PAGE_SIZE: Final = 50
FEED_MAX_PAGE_SIZE: Final = 100


def stats_blueprint(session: Callable[[], Session], time_zones: TimeZones) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session); `time_zones` is the app's."""
    blueprint = Blueprint("stats", __name__, url_prefix=f"{API_PREFIX}/stats")

    @blueprint.get("/overview")
    def overview() -> dict[str, Any]:
        repository = StatsRepository(session())
        return repository.overview(game_filter_param(repository.known_accounts)).to_json()

    @blueprint.get("/achievements/global-percentage-distribution")
    def global_percentage_distribution() -> dict[str, Any]:
        repository = StatsRepository(session())
        return repository.global_percentage_distribution(game_filter_param(repository.known_accounts)).to_json()

    @blueprint.get("/games/summary")
    def game_summaries() -> list[dict[str, Any]]:
        repository = StatsRepository(session())
        # Parameters first: an invalid lang answers 400 before the account ids are looked up
        language = language_param()
        summaries = repository.game_summaries(language, game_filter_param(repository.known_accounts))
        # The whole list, although it grows with the database: the chart needs every value and the browser searches it.
        # Page it or make it smaller from about 2000 games on.
        return [summary.to_json() for summary in summaries]

    @blueprint.get("/achievements/missed")
    def missed_achievements() -> dict[str, Any]:
        language = language_param()
        query = MissedAchievementQuery(
            per_game=cap_param("per_game", TOP_PER_GAME),
            per_player=cap_param("per_player", TOP_PER_PLAYER),
            player=id_param("player"),
            app_id=id_param("app_id"),
            most_of_us=flag_param("most_of_us"),
            hide_dlc=flag_param("hide_dlc"),
            limit=limit_param(TOP_LIMIT, TOP_MAX_LIMIT),
            # Last: the other parameters are checked before the database is asked
            members=members_param(session()),
        )
        lists = AchievementListRepository(session())
        _check_filters(lists, query.player, query.app_id)
        return lists.missed_achievements(language, query).to_json()

    @blueprint.get("/achievements/rarest")
    def rarest_achievements() -> dict[str, Any]:
        language = language_param()
        query = RarestAchievementQuery(
            per_game=cap_param("per_game", TOP_PER_GAME),
            per_player=cap_param("per_player", TOP_PER_PLAYER),
            player=id_param("player"),
            app_id=id_param("app_id"),
            hide_dlc=flag_param("hide_dlc"),
            limit=limit_param(TOP_LIMIT, TOP_MAX_LIMIT),
            # Last: the other parameters are checked before the database is asked
            members=members_param(session()),
        )
        lists = AchievementListRepository(session())
        _check_filters(lists, query.player, query.app_id)
        return lists.rarest_achievements(language, query).to_json()

    @blueprint.get("/accounts/progress")
    def account_progress() -> list[dict[str, Any]]:
        return [
            AccountFigures.of(summary.account.account_id, summary.games, summary.progress).to_json()
            for summary in AccountStatsRepository(session()).summaries(members_param(session()))
            # None for a private profile
            if summary.games is not None and summary.progress is not None
        ]

    @blueprint.get("/accounts/rare-unlocks")
    def rare_unlocks() -> dict[str, Any]:
        return AchievementListRepository(session()).rare_unlocks(members_param(session())).to_json()

    @blueprint.get("/unlocks/recent")
    def recent_unlocks() -> dict[str, Any]:
        language = language_param()
        page, page_size = page_params(FEED_PAGE_SIZE, FEED_MAX_PAGE_SIZE)
        player, app_id = id_param("player"), id_param("app_id")
        feed = UnlockFeedRepository(session())
        query = UnlockFeedQuery(
            account_id=player,
            time_zone=time_zone_param(time_zones, feed.knows_time_zone),
            period=None,
            app_id=app_id,
            rare_only=flag_param("rare"),
            with_account=True,
            page=page,
            page_size=page_size,
            members=members_param(session()),
        )
        _check_filters(AchievementListRepository(session()), player, app_id)
        return feed.feed(language, query).to_json()

    @blueprint.get("/unlocks/summary")
    def unlocks_summary() -> dict[str, Any]:
        return UnlockFeedRepository(session()).summary(members_param(session())).to_json()

    return blueprint


def _check_filters(lists: AchievementListRepository, player: Optional[int], app_id: Optional[int]) -> None:
    """404 if the account or the game a list is filtered by does not exist."""
    if player is not None and not lists.account_exists(player):
        raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "player"})
    if app_id is not None and not lists.game_exists(app_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "app_id"})

