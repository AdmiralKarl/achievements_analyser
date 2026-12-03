"""Groups of player accounts and comparisons that are not stored (T12, CONVENTIONS.md §12). Every logged-in user sees,
changes and deletes every group; the rules are in groups.py.

    GET    /api/groups                         [{group_id, name, members: [{account_id, name, avatar_url}], and the
                                               figures of stats/overview}], by name
    POST   /api/groups                         {"name": "...", "members": [7, 8]}   create a group (201)
    GET    /api/groups/<id>                    one group
    PUT    /api/groups/<id>                    {"name": "...", "members": [7, 8]}   its new name and all its members
    DELETE /api/groups/<id>                    delete it for everyone; answers {group_id}
    GET    /api/groups/<id>/stats/overview     what its members reached together: {games: {total, owned_by_all,
                                               complemented}, achievements: {unlocked, total}, perfect_games: {total,
                                               only_together}, not_counted_games}; what that means is in
                                               group_dto.GroupOverview. Every field is null if fewer than two members count.
    GET    /api/groups/<id>/games?lang=        the games at least two counted members own, with the progress of each
                                               owner: [{app_id, name, name_english, header_url, achievements, unlocked,
                                               members: [{account_id, unlocked}]}]. unlocked: reached together, or by the
                                               member; null while unknown. Whoever does not own the game is not in members.

In all of these /api/groups/compare?members=7,8 may stand for /api/groups/<id>: accounts that are no stored group.

One group, also the answer to POST and PUT: {group_id, name, members: [{account_id, name, display_name, avatar_url,
last_fetched_at, left_out}]}, members by name. group_id and name are null for a comparison. left_out says why a member
counts nowhere in the group: "private" or "hidden" (group_dto.LeftOut), null for everyone who counts. Only here members
are said to be left out; the other answers just do not count them.

2 to 10 different members, else 400 invalid_parameter; that is also the answer to a member whose achievements are not
visible, unless it is in the group already. An unknown group or account answers 404 not_found, a name another group has
409 name_taken. The writing endpoints need the CSRF token (@auth_required checks it, see web/account.py).
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Optional

from flask import Blueprint, Response, jsonify
from flask_security import auth_required, current_user
from sqlalchemy.orm import Session

from achievements_analyser.database.group_repository import GroupRepository
from achievements_analyser.database.group_stats_repository import GroupStatsRepository
from achievements_analyser.group_dto import Group, GroupGame, GroupOverview
from achievements_analyser.groups import (
    GroupNameTakenError,
    GroupService,
    InvalidGroupNameError,
    InvalidMembersError,
    UnknownGroupError,
    UnknownMemberError,
)
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import MAX_ID, body_value, ids_param, language_param
from achievements_analyser.web.security import API_PREFIX
from achievements_analyser.web.timestamps import utc_iso


def groups_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("groups", __name__, url_prefix=f"{API_PREFIX}/groups")

    def service() -> GroupService:
        return GroupService(GroupRepository(session()))

    @blueprint.get("")
    def groups() -> Response:
        # The whole list: it grows with the groups someone creates by hand (CONVENTIONS.md §12)
        found = service().groups()
        overviews = GroupStatsRepository(session()).overviews([group.counted_accounts for group in found])
        return jsonify(
            [_list_entry_json(group) | _overview_json(overview) for group, overview in zip(found, overviews, strict=True)]
        )

    @blueprint.post("")
    @auth_required("session")
    def create() -> tuple[Response, int]:
        name, members = body_value("name", str), _members_value()
        with _api_errors():
            group = service().create(current_user.id, name, members)
        session().commit()
        return _group_json(group), 201

    @blueprint.get("/compare")
    @blueprint.get("/<int:group_id>")
    def group(group_id: Optional[int] = None) -> Response:
        return _group_json(_group_or_comparison(group_id))

    @blueprint.put("/<int:group_id>")
    @auth_required("session")
    def change(group_id: int) -> Response:
        name, members = body_value("name", str), _members_value()
        with _api_errors():
            group = service().change(_group_id(group_id), name, members)
        session().commit()
        return _group_json(group)

    @blueprint.delete("/<int:group_id>")
    @auth_required("session")
    def delete(group_id: int) -> Response:
        with _api_errors():
            service().delete(_group_id(group_id))
        session().commit()
        return jsonify(group_id=group_id)

    @blueprint.get("/compare/stats/overview")
    @blueprint.get("/<int:group_id>/stats/overview")
    def overview(group_id: Optional[int] = None) -> Response:
        accounts = _group_or_comparison(group_id).counted_accounts
        return jsonify(_overview_json(GroupStatsRepository(session()).overview(accounts)))

    @blueprint.get("/compare/games")
    @blueprint.get("/<int:group_id>/games")
    def games(group_id: Optional[int] = None) -> Response:
        # Parameters first: an invalid lang answers 400 before the group is looked up
        language = language_param()
        accounts = _group_or_comparison(group_id).counted_accounts
        # The whole list: limited by the members' libraries (CONVENTIONS.md §12, sorting in the browser)
        return jsonify([_game_json(game) for game in GroupStatsRepository(session()).games(accounts, language)])

    def _group_or_comparison(group_id: Optional[int]) -> Group:
        """The stored group, or without an id the accounts in ?members=."""
        with _api_errors():
            return service().comparison(ids_param("members")) if group_id is None else service().group(_group_id(group_id))

    return blueprint


@contextmanager
def _api_errors() -> Iterator[None]:
    """Turns what GroupService raises into the answers of the module docstring."""
    try:
        yield
    except UnknownGroupError:
        raise ApiError(404, ErrorCode.NOT_FOUND) from None
    except UnknownMemberError:
        raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "members"}) from None
    except InvalidMembersError:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "members"}) from None
    except InvalidGroupNameError:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "name"}) from None
    except GroupNameTakenError:
        raise ApiError(409, ErrorCode.NAME_TAKEN, {"parameter": "name"}) from None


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


def _list_entry_json(group: Group) -> dict[str, object]:
    return {
        "group_id": group.group_id,
        "name": group.name,
        "members": [
            {"account_id": member.account_id, "name": member.name, "avatar_url": member.avatar_url} for member in group.members
        ],
    }


def _overview_json(overview: Optional[GroupOverview]) -> dict[str, object]:
    if overview is None:
        return {"games": None, "achievements": None, "perfect_games": None, "not_counted_games": None}
    return {
        "games": {"total": overview.games, "owned_by_all": overview.owned_by_all, "complemented": overview.complemented},
        "achievements": {"unlocked": overview.unlocked, "total": overview.achievements},
        "perfect_games": {"total": overview.perfect_games, "only_together": overview.only_together},
        "not_counted_games": overview.not_counted_games,
    }


def _game_json(game: GroupGame) -> dict[str, object]:
    return {
        "app_id": game.app_id,
        "name": game.name,
        "name_english": game.name_english,
        "header_url": game.header_url,
        "achievements": game.achievements,
        "unlocked": game.unlocked,
        "members": [{"account_id": member.account_id, "unlocked": member.unlocked} for member in game.members],
    }


def _group_json(group: Group) -> Response:
    return jsonify(
        group_id=group.group_id,
        name=group.name,
        members=[
            {
                "account_id": member.account_id,
                "name": member.name,
                "display_name": member.display_name,
                "avatar_url": member.avatar_url,
                "last_fetched_at": utc_iso(member.last_fetched_at),
                "left_out": None if member.left_out is None else member.left_out.value,
            }
            for member in group.members
        ],
    )
