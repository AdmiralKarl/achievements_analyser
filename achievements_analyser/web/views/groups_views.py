"""Groups of player accounts and comparisons that are not stored. Every logged-in user sees, changes and deletes
every group; the rules are in services/group_service.py."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Optional

from flask import Blueprint
from flask_security import auth_required, current_user
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.group_dto import Group, GroupListEntry
from achievements_analyser.database.repositories.completion_history_repository import CompletionHistoryRepository
from achievements_analyser.database.repositories.group_repository import GroupRepository
from achievements_analyser.database.repositories.group_stats_repository import GroupStatsRepository
from achievements_analyser.services.completion_history_service import CompletionHistoryService
from achievements_analyser.services.group_service import GroupService, UnknownGroupError
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.group_param import group_errors
from achievements_analyser.web.params import MAX_ID, body_value, ids_param, language_param
from achievements_analyser.web.paths import API_PREFIX


def groups_blueprint(session: Callable[[], Session], uncertain_points: int) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session); `uncertain_points`: see
    CompletionHistory."""
    blueprint = Blueprint("groups", __name__, url_prefix=f"{API_PREFIX}/groups")

    def service() -> GroupService:
        return GroupService(GroupRepository(session()))

    @blueprint.get("")
    def groups() -> list[dict[str, Any]]:
        # The whole list: it grows with the groups someone creates by hand (docs/conventions.md §12)
        found = service().groups()
        figures = GroupStatsRepository(session()).figures([group.counted_accounts for group in found])
        return [GroupListEntry.of(group, of_group).to_json() for group, of_group in zip(found, figures, strict=True)]

    @blueprint.post("")
    @auth_required("session")
    def create() -> tuple[dict[str, Any], int]:
        name, members = body_value("name", str), _members_value()
        with group_errors():
            group = service().create(current_user.id, name, members)
        session().commit()
        return group.to_json(), 201

    @blueprint.get("/compare")
    @blueprint.get("/<int:group_id>")
    def group(group_id: Optional[int] = None) -> dict[str, Any]:
        return _group_or_comparison(group_id).to_json()

    @blueprint.put("/<int:group_id>")
    @auth_required("session")
    def change(group_id: int) -> dict[str, Any]:
        name, members = body_value("name", str), _members_value()
        with group_errors():
            group = service().change(_group_id(group_id), name, members)
        session().commit()
        return group.to_json()

    @blueprint.delete("/<int:group_id>")
    @auth_required("session")
    def delete(group_id: int) -> tuple[str, int]:
        with group_errors():
            service().delete(_group_id(group_id))
        session().commit()
        return "", 204

    @blueprint.get("/compare/stats/overview")
    @blueprint.get("/<int:group_id>/stats/overview")
    def overview(group_id: Optional[int] = None) -> dict[str, Any]:
        # Parameters first: an invalid lang answers 400 before the group is looked up
        language = language_param()
        accounts = _group_or_comparison(group_id).counted_accounts
        return GroupStatsRepository(session()).overview(accounts, language).to_json()

    @blueprint.get("/compare/stats/completion/history")
    @blueprint.get("/<int:group_id>/stats/completion/history")
    def completion_history(group_id: Optional[int] = None) -> dict[str, Any]:
        language = language_param()
        accounts = _group_or_comparison(group_id).counted_accounts
        service = CompletionHistoryService(CompletionHistoryRepository(session()), uncertain_points, datetime.now(UTC).date())
        return service.group(accounts, language).to_json()

    @blueprint.get("/compare/games")
    @blueprint.get("/<int:group_id>/games")
    def games(group_id: Optional[int] = None) -> list[dict[str, Any]]:
        language = language_param()
        accounts = _group_or_comparison(group_id).counted_accounts
        # The whole list: limited by the members' libraries (docs/conventions.md §12, sorting in the browser)
        return [game.to_json() for game in GroupStatsRepository(session()).games(accounts, language)]

    def _group_or_comparison(group_id: Optional[int]) -> Group:
        """The stored group, or without an id the accounts in ?members=."""
        with group_errors():
            return service().comparison(ids_param("members")) if group_id is None else service().group(_group_id(group_id))

    return blueprint


def _group_id(group_id: int) -> int:
    # A larger id would make the query fail instead of finding nothing
    if group_id > MAX_ID:
        raise UnknownGroupError(group_id)
    return group_id


def _members_value() -> list[int]:
    """The account ids in the JSON body; GroupService checks how many and which."""
    members = body_value("members", list)
    if not all(type(member) is int and 0 < member <= MAX_ID for member in members):
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "members"})
    return members

