"""Statistics over the database (CONVENTIONS.md §12). Every logged-in user sees them.

    GET /api/stats/overview
        games (total, with/without achievements, by app type), achievements and accounts in total
    GET /api/stats/achievements/global-percentage-distribution
        not archived achievements per 1 % of global unlock percentage
    GET /api/stats/games/global-percentage-summary?lang=<Language value>
        per game with achievements: mean global percentage, the rarest and the most common achievement

Every endpoint takes ?account=<id> (repeatable, see web/params.py): then only the games these accounts own
are counted. The number of accounts in the overview always covers all accounts.
Plain reading without logic, so the views use the repository directly (CONVENTIONS.md §4).
"""

from collections.abc import Callable

from flask import Blueprint, Response, jsonify
from sqlalchemy.orm import Session

from achievements_analyser.database.stats_repository import StatsRepository
from achievements_analyser.stats_dto import AchievementPercent
from achievements_analyser.web.params import game_filter_param, language_param
from achievements_analyser.web.security import API_PREFIX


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

    return blueprint


def _achievement_json(achievement: AchievementPercent) -> dict[str, object]:
    return {"api_name": achievement.api_name, "name": achievement.name, "global_percent": achievement.global_percent}
