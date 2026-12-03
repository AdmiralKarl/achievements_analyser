"""Groups of player accounts and comparisons that are not stored (T12, CONVENTIONS.md §12). Every logged-in user sees,
changes and deletes every group; the rules are in groups.py.

    GET    /api/groups                         [{group_id, name, members: [{account_id, name, avatar_url}]}], by name
    POST   /api/groups                         {"name": "...", "members": [7, 8]}   create a group (201)
    GET    /api/groups/<id>                    one group
    PUT    /api/groups/<id>                    {"name": "...", "members": [7, 8]}   its new name and all its members
    DELETE /api/groups/<id>                    delete it for everyone; answers {group_id}
    GET    /api/groups/compare?members=7,8     the same as one group, for accounts that are no stored group

One group, also the answer to POST and PUT: {group_id, name, members: [{account_id, name, display_name, avatar_url,
last_fetched_at, left_out}]}, members by name. group_id and name are null for a comparison. left_out says why a member
counts nowhere in the group: "private" or "hidden" (group_dto.LeftOut), null for everyone who counts.

2 to 10 different members, else 400 invalid_parameter; that is also the answer to a member whose achievements are not
visible, unless it is in the group already. An unknown group or account answers 404 not_found, a name another group has
409 name_taken. The writing endpoints need the CSRF token (@auth_required checks it, see web/account.py).
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from flask import Blueprint, Response, jsonify
from flask_security import auth_required, current_user
from sqlalchemy.orm import Session

from achievements_analyser.database.group_repository import GroupRepository
from achievements_analyser.group_dto import Group
from achievements_analyser.groups import (
    GroupNameTakenError,
    GroupService,
    InvalidGroupNameError,
    InvalidMembersError,
    UnknownGroupError,
    UnknownMemberError,
)
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import MAX_ID, body_value, ids_param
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
        return jsonify([_list_entry_json(group) for group in service().groups()])

    @blueprint.post("")
    @auth_required("session")
    def create() -> tuple[Response, int]:
        name, members = body_value("name", str), _members_value()
        with _api_errors():
            group = service().create(current_user.id, name, members)
        session().commit()
        return _group_json(group), 201

    @blueprint.get("/<int:group_id>")
    def group(group_id: int) -> Response:
        with _api_errors():
            return _group_json(service().group(_group_id(group_id)))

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

    @blueprint.get("/compare")
    def comparison() -> Response:
        with _api_errors():
            return _group_json(service().comparison(ids_param("members")))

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
