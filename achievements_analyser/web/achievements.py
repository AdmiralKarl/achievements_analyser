"""Achievements of all games (CONVENTIONS.md §12). Every logged-in user sees them.

    GET /api/achievements/search?q=<text>&descriptions=0&app_id=&lang=&page=1&page_size=50
        achievements whose name matches q (3 to 100 characters), in the requested language or in English and also with
        typing errors; descriptions=1: also those whose description contains q. app_id: only this game (404 if
        unknown). Best hits first; what matches and the order: AchievementSearchRepository.
        Answer: {items, total, games, page, page_size}. games: how many games the hits of all pages belong to. Each item
        is a row as in the other lists of achievements (web/achievement_json.py) with name_english, found_in ("name",
        "name_english" or "description"), owners and have. A hidden description is searched too; as everywhere it is
        in the answer, and the frontend covers it.

With ?group=<id> or ?members=7,8 (web/group_param.py) the hits stay the same; owners and have then only count the members.
Plain reading without logic, so the views use the repository directly (CONVENTIONS.md §4).
"""

from collections.abc import Callable
from typing import Final

from flask import Blueprint, Response, jsonify
from sqlalchemy.orm import Session

from achievements_analyser.database.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.achievement_search_repository import AchievementSearchRepository
from achievements_analyser.dto.achievement_search import AchievementSearchQuery
from achievements_analyser.web.achievement_json import listed_achievement_json
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.group_param import members_param
from achievements_analyser.web.params import flag_param, id_param, language_param, page_params, search_param
from achievements_analyser.web.security import API_PREFIX

# The frontend searches from the same length on
SEARCH_MIN_LENGTH: Final = 3
SEARCH_MAX_LENGTH: Final = 100
SEARCH_PAGE_SIZE: Final = 50
SEARCH_MAX_PAGE_SIZE: Final = 100


def achievements_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("achievements", __name__, url_prefix=f"{API_PREFIX}/achievements")

    @blueprint.get("/search")
    def search() -> Response:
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
        result = AchievementSearchRepository(session()).search(language, query)
        return jsonify(
            items=[
                listed_achievement_json(item.achievement)
                | {"name_english": item.name_english, "found_in": item.found_in.value, "owners": item.owners, "have": item.have}
                for item in result.items
            ],
            total=result.total,
            games=result.games,
            page=result.page,
            page_size=result.page_size,
        )

    return blueprint
