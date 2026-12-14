"""Achievements of all games. Plain reading without logic, so the views use the repositories directly
(CONVENTIONS.md §4)."""

from collections.abc import Callable
from typing import Any, Final

from flask import Blueprint
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.achievement_search_dto import AchievementSearchQuery
from achievements_analyser.database.repositories.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.repositories.achievement_search_repository import AchievementSearchRepository
from achievements_analyser.web.auth.security import API_PREFIX
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.group_param import members_param
from achievements_analyser.web.params import flag_param, id_param, language_param, page_params, search_param

# The frontend searches from the same length on
SEARCH_MIN_LENGTH: Final = 3
SEARCH_MAX_LENGTH: Final = 100
SEARCH_PAGE_SIZE: Final = 50
SEARCH_MAX_PAGE_SIZE: Final = 100


def achievements_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("achievements", __name__, url_prefix=f"{API_PREFIX}/achievements")

    @blueprint.get("/search")
    def search() -> dict[str, Any]:
        language = language_param()
        page, page_size = page_params(SEARCH_PAGE_SIZE, SEARCH_MAX_PAGE_SIZE)
        query = AchievementSearchQuery(
            text=search_param("q", SEARCH_MIN_LENGTH, SEARCH_MAX_LENGTH),
            in_descriptions=flag_param("descriptions"),
            app_id=id_param("app_id"),
            page=page,
            page_size=page_size,
            # Last: the other parameters are checked before the database is asked
            members=members_param(session()),
        )
        if query.app_id is not None and not AchievementListRepository(session()).game_exists(query.app_id):
            raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "app_id"})
        return AchievementSearchRepository(session()).search(language, query).to_json()

    return blueprint
