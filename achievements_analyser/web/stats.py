"""Statistics over the database (CONVENTIONS.md §12). Every logged-in user sees them.

    GET /api/stats/overview
        games (total, with/without achievements, by app type), achievements and accounts in total
    GET /api/stats/achievements/global-percentage-distribution
        not archived achievements per 1 % of global unlock percentage
    GET /api/stats/games/global-percentage-summary?lang=<Language value>
        per game with achievements: mean global percentage, the rarest and the most common achievement
    GET /api/stats/achievements/missed?lang=&per_game=3&per_player=10&player=&app_id=&most_of_us=0&hide_dlc=0&limit=100
        "easily missed": achievements most players have, but some of ours lack in a game they started. A top list,
        not pages: at most MISSED_MAX_LIMIT rows. One row per achievement with every account lacking it; the rules
        of the limits are in AchievementListRepository.missed_achievements. per_game and per_player take a number
        or "all". player=<id>: only what this account lacks; app_id: only this game (both 404 if unknown).
        most_of_us=1 (beta): only achievements most of our players with a start in the game have.
        Answer: {items, has_more, not_counted_games}.

The first three endpoints take ?account=<id> (repeatable, see web/params.py): then only the games these accounts own
are counted. The number of accounts in the overview always covers all accounts. "missed" does not: there the
accounts are what the list is about, and ?player= picks one.
Plain reading without logic, so the views use the repository directly (CONVENTIONS.md §4).
"""

from collections.abc import Callable
from typing import Final

from flask import Blueprint, Response, jsonify
from sqlalchemy.orm import Session

from achievements_analyser.achievement_list_dto import MissedAchievementQuery
from achievements_analyser.database.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.stats_repository import StatsRepository
from achievements_analyser.stats_dto import AchievementPercent
from achievements_analyser.web.achievement_json import listed_achievement_json
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import cap_param, flag_param, game_filter_param, id_param, language_param, limit_param
from achievements_analyser.web.security import API_PREFIX

# Defaults decided at the prototype (PLAN.md T6)
MISSED_PER_GAME: Final = 3
MISSED_PER_PLAYER: Final = 10
MISSED_LIMIT: Final = 100
MISSED_MAX_LIMIT: Final = 200
# Only there to keep the numbers sane
MAX_CAP: Final = 1000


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
            achievements={"total": stats.achievements},
            accounts={"total": stats.accounts},
        )

    @blueprint.get("/achievements/global-percentage-distribution")
    def global_percentage_distribution() -> Response:
        repository = StatsRepository(session())
        histogram = repository.global_percentage_distribution(game_filter_param(repository))
        return jsonify(bin_width=histogram.bin_width, counts=list(histogram.counts))

    @blueprint.get("/games/global-percentage-summary")
    def global_percentage_summary() -> Response:
        repository = StatsRepository(session())
        # Parameters first: an invalid lang answers 400 before the account ids are looked up
        language = language_param()
        summaries = repository.game_percentage_summary(language, game_filter_param(repository))
        # The whole list without paging: it stays small for now (CONVENTIONS.md §12, exception for the list of games)
        return jsonify([
            {
                "app_id": summary.app_id,
                "name": summary.name,
                "achievement_count": summary.achievement_count,
                "average": summary.average,
                "rarest": _achievement_json(summary.rarest),
                "most_common": _achievement_json(summary.most_common),
            }
            for summary in summaries
        ])

    @blueprint.get("/achievements/missed")
    def missed_achievements() -> Response:
        language = language_param()
        query = MissedAchievementQuery(
            per_game=cap_param("per_game", MISSED_PER_GAME, MAX_CAP),
            per_player=cap_param("per_player", MISSED_PER_PLAYER, MAX_CAP),
            player=id_param("player"),
            app_id=id_param("app_id"),
            most_of_us=flag_param("most_of_us"),
            hide_dlc=flag_param("hide_dlc"),
            limit=limit_param(MISSED_LIMIT, MISSED_MAX_LIMIT),
        )
        lists = AchievementListRepository(session())
        if query.player is not None and not lists.account_exists(query.player):
            raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "player"})
        if query.app_id is not None and not lists.game_exists(query.app_id):
            raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "app_id"})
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

    return blueprint


def _achievement_json(achievement: AchievementPercent) -> dict[str, object]:
    return {"api_name": achievement.api_name, "name": achievement.name, "global_percent": achievement.global_percent}
