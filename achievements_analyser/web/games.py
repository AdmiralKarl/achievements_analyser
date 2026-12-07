"""The games: their names, and one game with how our players stand in it, for the game page (T7, CONVENTIONS.md §12).
Every logged-in user sees them.

    GET /api/games?lang=<Language value>
        [{app_id, name, name_english}] of every game with achievements, for choosing a game in a filter
    GET /api/games/<app_id>?lang=<Language value>
        head of the game page: name, header, store data and the figures of its achievements
        (number, archived ones, sets, mean global percentage, rarest)
    GET /api/games/<app_id>/achievements?lang=<Language value>
        every set with its achievements in Steam's order, without archived ones
    GET /api/games/<app_id>/accounts
        every public account owning the game, with playtime and its unlocks (api_name → time);
        unlocks is null while they were never fetched (CONVENTIONS.md §12)
    GET /api/games/<app_id>/achievements/<api_name>/accounts
        who of us has one achievement: the public accounts that started the game, by name, each with playtime,
        unlocked and unlocked_at. For the panel below a row of the lists of single achievements, which loads it
        when opened; the game page has all of it from /accounts already. Unknown or archived achievement → 404.

The two endpoints about accounts take ?group=<id> or ?members=7,8 (web/group_param.py): then only the members of this
group or comparison.

All of a game at once, without pages: the browser searches, filters and sorts, even for 5000 achievements
(CONVENTIONS.md §12, PLAN.md T7). An unknown app id answers 404 not_found.
Percentages are 0–100. Plain reading without logic, so the views use the repository directly (CONVENTIONS.md §4).
"""

from collections.abc import Callable

from flask import Blueprint, Response, jsonify
from sqlalchemy.orm import Session

from achievements_analyser.database.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.game_stats_repository import GameStatsRepository
from achievements_analyser.dto.achievement_list import AchievementAccount
from achievements_analyser.dto.game_stats import GameAchievementFigures, GameAchievementSet, GameHead, GameOwner
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.group_param import members_param
from achievements_analyser.web.params import MAX_ID, language_param
from achievements_analyser.web.security import API_PREFIX
from achievements_analyser.web.timestamps import utc_iso


def games_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("games", __name__, url_prefix=f"{API_PREFIX}/games")

    @blueprint.get("")
    def games() -> Response:
        # The whole list: the browser searches it, and a name is little data (CONVENTIONS.md §12)
        return jsonify([
            {"app_id": game.app_id, "name": game.name, "name_english": game.name_english}
            for game in GameStatsRepository(session()).names(language_param())
        ])

    @blueprint.get("/<int:app_id>")
    def game(app_id: int) -> Response:
        # Parameters first: an invalid lang answers 400 before the game is looked up
        language = language_param()
        head = GameStatsRepository(session()).head(app_id, language) if app_id <= MAX_ID else None
        if head is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        return jsonify(_head_json(head))

    @blueprint.get("/<int:app_id>/achievements")
    def achievements(app_id: int) -> Response:
        language = language_param()
        repository = _repository_or_404(session(), app_id)
        return jsonify([_set_json(achievement_set) for achievement_set in repository.achievement_sets(app_id, language)])

    @blueprint.get("/<int:app_id>/accounts")
    def accounts(app_id: int) -> Response:
        repository = _repository_or_404(session(), app_id)
        return jsonify([_owner_json(owner) for owner in repository.owners(app_id, members_param(session()))])

    # path: an api name is the developer's choice and might contain a slash
    @blueprint.get("/<int:app_id>/achievements/<path:api_name>/accounts")
    def achievement_accounts(app_id: int, api_name: str) -> Response:
        members = members_param(session())
        lists = AchievementListRepository(session())
        accounts = lists.achievement_accounts(app_id, api_name, members) if app_id <= MAX_ID else None
        if accounts is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        return jsonify([_achievement_account_json(account) for account in accounts])

    return blueprint


def _repository_or_404(session: Session, app_id: int) -> GameStatsRepository:
    repository = GameStatsRepository(session)
    # A larger id would make the query fail instead of finding nothing
    if app_id > MAX_ID or not repository.game_exists(app_id):
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return repository


def _head_json(head: GameHead) -> dict[str, object]:
    return {
        "app_id": head.app_id,
        "name": head.name,
        "header_url": head.header_url,
        "app_type": head.app_type.value,
        "release_date": utc_iso(head.release_date),
        "original_release_date": utc_iso(head.original_release_date),
        "is_early_access": head.is_early_access,
        "achievements": _figures_json(head.achievements),
    }


def _figures_json(figures: GameAchievementFigures) -> dict[str, object]:
    rarest = figures.rarest
    return {
        "total": figures.total,
        "archived": figures.archived,
        "sets": figures.sets,
        "average_percent": figures.average_percent,
        "rarest": None
        if rarest is None
        else {
            "global_percent": rarest.global_percent,
            "count": rarest.count,
            "achievement": None
            if rarest.achievement is None
            else {"api_name": rarest.achievement.api_name, "name": rarest.achievement.name, "icon_url": rarest.achievement.icon_url},
        },
    }


def _set_json(achievement_set: GameAchievementSet) -> dict[str, object]:
    """set_id 0 is the default set; a set with dlc_app_id is a DLC, any other a category of the game."""
    return {
        "set_id": achievement_set.set_id,
        "name": achievement_set.name,
        "dlc_app_id": achievement_set.dlc_app_id,
        "achievements": [
            {
                "api_name": achievement.api_name,
                "name": achievement.name,
                "description": achievement.description,
                "hidden": achievement.hidden,
                "icon_url": achievement.icon_url,
                "icon_gray_url": achievement.icon_gray_url,
                "global_percent": achievement.global_percent,
            }
            for achievement in achievement_set.achievements
        ],
    }


def _owner_json(owner: GameOwner) -> dict[str, object]:
    return {
        "account_id": owner.account_id,
        "name": owner.name,
        "avatar_url": owner.avatar_url,
        "playtime_minutes": owner.playtime_minutes,
        "achievements_status": owner.achievements_status.value,
        "unlocks": None if owner.unlocks is None else {api_name: utc_iso(moment) for api_name, moment in owner.unlocks.items()},
    }


def _achievement_account_json(account: AchievementAccount) -> dict[str, object]:
    return {
        "account_id": account.account_id,
        "name": account.name,
        "avatar_url": account.avatar_url,
        "playtime_minutes": account.playtime_minutes,
        "unlocked": account.unlocked,
        "unlocked_at": utc_iso(account.unlocked_at),
    }
