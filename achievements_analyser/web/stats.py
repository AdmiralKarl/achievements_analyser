"""Statistics over the database (CONVENTIONS.md §12). Every logged-in user sees them.

    GET /api/stats/overview
        games (total, with/without achievements, by app type), achievements (total and rare, i.e. below 10 %), accounts and stored groups
    GET /api/stats/achievements/global-percentage-distribution
        not archived achievements per 0.1 % of global unlock percentage, as fine as Steam's values
    GET /api/stats/games/summary?lang=<Language value>
        every game, for the list of all games: [{app_id, name, name_english, header_url, app_type, achievements, owners,
        percentages}]. owners: our public accounts that own it. percentages: {average, rarest, most_common}, the mean
        global percentage and the rarest and most common achievement; null without achievements
    GET /api/stats/achievements/missed?lang=&per_game=3&per_player=10&player=&app_id=&most_of_us=0&hide_dlc=0&limit=100
        "easily missed": achievements most players have, but some of ours lack in a game they started. A top list,
        not pages: at most TOP_MAX_LIMIT rows. One row per achievement with every account lacking it; the rules
        of the limits are in AchievementListRepository.missed_achievements. per_game and per_player take a number
        or "all". player=<id>: only what this account lacks; app_id: only this game (both 404 if unknown).
        With player per_player does not apply, with app_id neither limit does.
        most_of_us=1 (beta): only achievements most of our players with a start in the game have.
        Answer: {items, has_more, not_counted_games}.
    GET /api/stats/achievements/rarest?lang=&per_game=3&per_player=10&player=&app_id=&hide_dlc=0&limit=100
        the rarest achievements our public accounts have, as a top list like "missed" and with the same parameters
        (no most_of_us). One row per achievement with every account that has it (unlocked_by, with the date). Order and
        limits: AchievementListRepository.rarest_achievements. Answer: {items, has_more, not_counted_games}.
    GET /api/stats/accounts/progress
        per public account the figures of the list of players: [{account_id, games_with_achievements,
        unlocked_achievements, average_completion, perfect_games, not_counted_games}]. Names and avatars: /api/accounts.
    GET /api/stats/accounts/rare-unlocks
        per public account with known unlocks, how many of them are below 1, 5 and 10 % ("below") and the lowest
        percentage; "achievements": how many different achievements they have together. All limits at once, so
        switching between them needs no new request. Answer: {accounts, achievements, not_counted_games}.
    GET /api/stats/unlocks/recent?lang=&tz=&page=1&page_size=50&player=&app_id=&rare=0
        what our public accounts unlocked, latest first, grouped by account, game and day in the time zone tz. A page
        counts groups. Each group: account, app_id, game_name, header_url, day, count, rarest_percent,
        first_unlocked_at, last_unlocked_at and its latest achievements (at most UnlockFeedRepository.MAX_PER_GROUP,
        so count can be higher). rare=1: only achievements below 10 %. Answer: {items, days, total, page, page_size,
        unlocks, undated, not_counted_games}. days: all unlocks of the days on this page, also those on other pages;
        unlocks: over all pages; undated: those that match the filters, but have no time and are not in the list.
    GET /api/stats/unlocks/summary
        the figures of the tiles "Rarity" and "Activity" over our public accounts: {recent: {days, unlocks},
        rare: {below, achievements}, last_fetched_at}. recent: unlocks of the last `days` days; rare: different
        achievements below `below` percent; last_fetched_at: the latest sync, null without an account.

The first three endpoints take ?account=<id> (repeatable, see web/params.py): then only the games these accounts own
are counted. The numbers of accounts and groups in the overview always cover all of them. The others do not: there the accounts
are what the answer is about, and ?player= picks one for "missed", "rarest" and "recent". With ?group=<id> or
?members=7,8 (web/group_param.py) "our accounts" are only the members of this group or comparison, in every respect.
Plain reading without logic, so the views use the repository directly (CONVENTIONS.md §4).
"""

from collections.abc import Callable, Mapping
from typing import Final, Optional

from flask import Blueprint, Response, jsonify
from sqlalchemy.orm import Session

from achievements_analyser.achievement_list_dto import MissedAchievementQuery, RarestAchievementQuery
from achievements_analyser.database.account_stats_repository import AccountStatsRepository
from achievements_analyser.database.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.stats_repository import StatsRepository
from achievements_analyser.database.unlock_feed_repository import UnlockFeedRepository
from achievements_analyser.stats_dto import AchievementPercent
from achievements_analyser.unlock_feed_dto import UnlockFeedQuery
from achievements_analyser.web.achievement_json import listed_achievement_json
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
from achievements_analyser.web.security import API_PREFIX
from achievements_analyser.web.timestamps import utc_iso
from achievements_analyser.web.unlock_feed_json import unlock_feed_json

# Defaults of the top lists "missed" and "rarest", decided at the prototypes (PLAN.md T6, T9)
TOP_PER_GAME: Final = 3
TOP_PER_PLAYER: Final = 10
TOP_LIMIT: Final = 100
TOP_MAX_LIMIT: Final = 200
# Only there to keep the numbers sane
MAX_CAP: Final = 1000
# Groups per page of the feed
FEED_PAGE_SIZE: Final = 50
FEED_MAX_PAGE_SIZE: Final = 100


def stats_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("stats", __name__, url_prefix=f"{API_PREFIX}/stats")

    @blueprint.get("/overview")
    def overview() -> Response:
        repository = StatsRepository(session())
        stats = repository.overview(game_filter_param(repository))
        return jsonify(
            games={
                "total": stats.games.total,
                "with_achievements": stats.games.with_achievements,
                "without_achievements": stats.games.without_achievements,
                "by_app_type": {app_type.value: count for app_type, count in stats.games.by_app_type.items()},
            },
            achievements={"total": stats.achievements.total, "rare": stats.achievements.rare},
            accounts={"total": stats.accounts},
            groups={"total": stats.groups},
        )

    @blueprint.get("/achievements/global-percentage-distribution")
    def global_percentage_distribution() -> Response:
        repository = StatsRepository(session())
        histogram = repository.global_percentage_distribution(game_filter_param(repository))
        return jsonify(bin_width=histogram.bin_width, counts=list(histogram.counts))

    @blueprint.get("/games/summary")
    def game_summaries() -> Response:
        repository = StatsRepository(session())
        # Parameters first: an invalid lang answers 400 before the account ids are looked up
        language = language_param()
        summaries = repository.game_summaries(language, game_filter_param(repository))
        # The whole list without paging: it stays small for now (CONVENTIONS.md §12, exception for the list of games)
        return jsonify([
            {
                "app_id": summary.app_id,
                "name": summary.name,
                "name_english": summary.name_english,
                "header_url": summary.header_url,
                "app_type": summary.app_type.value,
                "achievements": summary.achievements,
                "owners": summary.owners,
                "percentages": None
                if summary.percentages is None
                else {
                    "average": summary.percentages.average,
                    "rarest": _achievement_json(summary.percentages.rarest),
                    "most_common": _achievement_json(summary.percentages.most_common),
                },
            }
            for summary in summaries
        ])

    @blueprint.get("/achievements/missed")
    def missed_achievements() -> Response:
        language = language_param()
        query = MissedAchievementQuery(
            per_game=cap_param("per_game", TOP_PER_GAME, MAX_CAP),
            per_player=cap_param("per_player", TOP_PER_PLAYER, MAX_CAP),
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
        result = lists.missed_achievements(language, query)
        return jsonify(
            items=[
                listed_achievement_json(item.achievement)
                | {
                    "missing": [
                        {
                            "account_id": account.account_id,
                            "name": account.name,
                            "avatar_url": account.avatar_url,
                            "playtime_minutes": account.playtime_minutes,
                        }
                        for account in item.missing
                    ],
                    "owners": item.owners,
                }
                for item in result.items
            ],
            has_more=result.has_more,
            not_counted_games=result.not_counted_games,
        )

    @blueprint.get("/achievements/rarest")
    def rarest_achievements() -> Response:
        language = language_param()
        query = RarestAchievementQuery(
            per_game=cap_param("per_game", TOP_PER_GAME, MAX_CAP),
            per_player=cap_param("per_player", TOP_PER_PLAYER, MAX_CAP),
            player=id_param("player"),
            app_id=id_param("app_id"),
            hide_dlc=flag_param("hide_dlc"),
            limit=limit_param(TOP_LIMIT, TOP_MAX_LIMIT),
            # Last: the other parameters are checked before the database is asked
            members=members_param(session()),
        )
        lists = AchievementListRepository(session())
        _check_filters(lists, query.player, query.app_id)
        result = lists.rarest_achievements(language, query)
        return jsonify(
            items=[
                listed_achievement_json(item.achievement)
                | {
                    "unlocked_by": [
                        {
                            "account_id": account.account_id,
                            "name": account.name,
                            "avatar_url": account.avatar_url,
                            "unlocked_at": utc_iso(account.unlocked_at),
                        }
                        for account in item.unlocked_by
                    ],
                    "owners": item.owners,
                }
                for item in result.items
            ],
            has_more=result.has_more,
            not_counted_games=result.not_counted_games,
        )

    @blueprint.get("/accounts/progress")
    def account_progress() -> Response:
        return jsonify([
            {
                "account_id": summary.account.id,
                "games_with_achievements": summary.games.with_achievements,
                "unlocked_achievements": summary.progress.unlocked,
                "average_completion": summary.progress.average_completion,
                "perfect_games": summary.progress.perfect_games,
                "not_counted_games": summary.games.not_counted,
            }
            for summary in AccountStatsRepository(session()).summaries(members_param(session()))
            # None for a private profile
            if summary.games is not None and summary.progress is not None
        ])

    @blueprint.get("/accounts/rare-unlocks")
    def rare_unlocks() -> Response:
        result = AchievementListRepository(session()).rare_unlocks(members_param(session()))
        return jsonify(
            accounts=[
                {
                    "account_id": account.account_id,
                    "name": account.name,
                    "avatar_url": account.avatar_url,
                    "lowest_percent": account.lowest_percent,
                    "below": _below_json(account.below),
                }
                for account in result.accounts
            ],
            achievements={"below": _below_json(result.achievements_below)},
            not_counted_games=result.not_counted_games,
        )

    @blueprint.get("/unlocks/recent")
    def recent_unlocks() -> Response:
        language = language_param()
        page, page_size = page_params(FEED_PAGE_SIZE, FEED_MAX_PAGE_SIZE)
        player, app_id = id_param("player"), id_param("app_id")
        feed = UnlockFeedRepository(session())
        query = UnlockFeedQuery(
            account_id=player,
            time_zone=time_zone_param(feed.knows_time_zone),
            period=None,
            app_id=app_id,
            rare_only=flag_param("rare"),
            page=page,
            page_size=page_size,
            members=members_param(session()),
        )
        _check_filters(AchievementListRepository(session()), player, app_id)
        return unlock_feed_json(feed.feed(language, query), with_account=True)

    @blueprint.get("/unlocks/summary")
    def unlocks_summary() -> Response:
        result = UnlockFeedRepository(session()).summary(members_param(session()))
        return jsonify(
            recent={"days": result.recent_days, "unlocks": result.recent_unlocks},
            rare={"below": result.rare_below, "achievements": result.rare_achievements},
            last_fetched_at=utc_iso(result.last_fetched_at),
        )

    return blueprint


def _check_filters(lists: AchievementListRepository, player: Optional[int], app_id: Optional[int]) -> None:
    """404 if the account or the game a list is filtered by does not exist."""
    if player is not None and not lists.account_exists(player):
        raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "player"})
    if app_id is not None and not lists.game_exists(app_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "app_id"})


def _below_json(below: Mapping[int, int]) -> dict[str, int]:
    """Keys of a JSON object are text: {"1": 12, "5": 40, "10": 81}."""
    return {str(limit): count for limit, count in below.items()}


def _achievement_json(achievement: AchievementPercent) -> dict[str, object]:
    return {"api_name": achievement.api_name, "name": achievement.name, "global_percent": achievement.global_percent}
