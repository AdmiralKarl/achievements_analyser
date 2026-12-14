"""The group in the address of an endpoint (T12, CONVENTIONS.md §12), and what GroupService raises as answers.

    ?group=<id>      only the members of this stored group count
    ?members=7,8     the same for a comparison that is not stored

Both together → 400 invalid_parameter. An unknown group or account → 404 not_found, fewer than 2 or more than 10
different members → 400 invalid_parameter, with the parameter in the details.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Optional

from flask import request
from sqlalchemy.orm import Session

from achievements_analyser.database.repositories.group_repository import GroupRepository
from achievements_analyser.services.group_service import (
    GroupNameTakenError,
    GroupService,
    InvalidGroupNameError,
    InvalidMembersError,
    UnknownGroupError,
    UnknownMemberError,
)
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import id_param, ids_param


def members_param(session: Session) -> Optional[frozenset[int]]:
    """The accounts a list or a figure is limited to; None without a group. Members that are left out are not in it, so
    it can be empty."""
    group_id = id_param("group")
    if group_id is None and "members" not in request.args:
        return None
    if group_id is not None and "members" in request.args:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "members"})
    service = GroupService(GroupRepository(session))
    with group_errors():
        try:
            group = service.comparison(ids_param("members")) if group_id is None else service.group(group_id)
        except UnknownGroupError:
            raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "group"}) from None
    return group.counted_accounts


@contextmanager
def group_errors() -> Iterator[None]:
    """Turns what GroupService raises into the answers of the API."""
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
