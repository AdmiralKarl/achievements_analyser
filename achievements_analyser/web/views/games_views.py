"""The games, and one game with how our players stand in it, for the game page. Plain reading without logic, so
the views use the repositories directly (CONVENTIONS.md §4)."""

from collections.abc import Callable
from typing import Any

from flask import Blueprint
from sqlalchemy.orm import Session

from achievements_analyser.database.repositories.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.repositories.game_stats_repository import GameStatsRepository
from achievements_analyser.web.auth.security import API_PREFIX
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.group_param import members_param
from achievements_analyser.web.params import MAX_ID, language_param


def games_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("games", __name__, url_prefix=f"{API_PREFIX}/games")

    @blueprint.get("")
    def games() -> list[dict[str, Any]]:
        # The whole list: the browser searches it, and a name is little data (CONVENTIONS.md §12)
        return [game.to_json() for game in GameStatsRepository(session()).names(language_param())]

    @blueprint.get("/<int:app_id>")
    def game(app_id: int) -> dict[str, Any]:
        # Parameters first: an invalid lang answers 400 before the game is looked up
        language = language_param()
        head = GameStatsRepository(session()).head(app_id, language) if app_id <= MAX_ID else None
        if head is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        return head.to_json()

    @blueprint.get("/<int:app_id>/achievements")
    def achievements(app_id: int) -> list[dict[str, Any]]:
        language = language_param()
        repository = _repository_or_404(session(), app_id)
        # Every set at once, even for 5000 achievements: the browser searches, filters and sorts (CONVENTIONS.md §12)
        return [achievement_set.to_json() for achievement_set in repository.achievement_sets(app_id, language)]

    @blueprint.get("/<int:app_id>/accounts")
    def accounts(app_id: int) -> list[dict[str, Any]]:
        repository = _repository_or_404(session(), app_id)
        return [owner.to_json() for owner in repository.owners(app_id, members_param(session()))]

    # path: an api name is the developer's choice and might contain a slash
    @blueprint.get("/<int:app_id>/achievements/<path:api_name>/accounts")
    def achievement_accounts(app_id: int, api_name: str) -> list[dict[str, Any]]:
        members = members_param(session())
        lists = AchievementListRepository(session())
        accounts = lists.achievement_accounts(app_id, api_name, members) if app_id <= MAX_ID else None
        if accounts is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        return [account.to_json() for account in accounts]

    return blueprint


def _repository_or_404(session: Session, app_id: int) -> GameStatsRepository:
    repository = GameStatsRepository(session)
    # A larger id would make the query fail instead of finding nothing
    if app_id > MAX_ID or not repository.game_exists(app_id):
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return repository

