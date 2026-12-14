"""User management. Who may manage whom: services/user_admin_service.py."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Optional

from flask import Blueprint, request
from flask_security import Security, current_user, hash_password
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.user_admin_dto import DeletedUser, UserList
from achievements_analyser.core.user_enums import RoleName
from achievements_analyser.database.repositories.web_user_repository import WebUserRepository
from achievements_analyser.services.user_admin_service import (
    Actor,
    NotAllowedError,
    UnknownUserError,
    UserAdminService,
    UsernameTakenError,
    grantable_roles,
)
from achievements_analyser.web.auth.security import require_fresh_login
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import MAX_ID, body_value
from achievements_analyser.web.paths import API_PREFIX


def admin_users_blueprint(session: Callable[[], Session], security: Security) -> Blueprint:
    blueprint = Blueprint("admin_users", __name__, url_prefix=f"{API_PREFIX}/admin/users")

    def service() -> UserAdminService:
        return UserAdminService(WebUserRepository(session()))

    def changed(user_id: int) -> dict[str, Any]:
        session().commit()
        return service().user(_actor(), user_id).to_json()

    @blueprint.before_request
    def changes_need_a_fresh_login() -> None:
        if request.method != "GET":
            require_fresh_login()

    @blueprint.get("")
    def users() -> dict[str, Any]:
        actor = _actor()
        return UserList(users=service().users(actor), grantable_roles=list(grantable_roles(actor.roles))).to_json()

    @blueprint.post("")
    def create() -> tuple[dict[str, Any], int]:
        message, username = security.username_util.validate(body_value("username", str))
        if message is not None or username is None:
            raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "username"})
        password_hash = _password_hash(security, username)
        roles = _roles(_body())
        with _errors():
            user = service().create(_actor(), username, password_hash, roles)
        session().commit()
        return user.to_json(), 201

    @blueprint.patch("/<int:user_id>")
    def change(user_id: int) -> dict[str, Any]:
        body = _body()
        if not body.keys() & {"roles", "active"}:
            raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "roles"})
        with _errors():
            if "roles" in body:
                service().set_roles(_actor(), _user_id(user_id), _roles(body))
            if "active" in body:
                service().set_active(_actor(), _user_id(user_id), body_value("active", bool))
        return changed(user_id)

    @blueprint.put("/<int:user_id>/password")
    def set_password(user_id: int) -> dict[str, Any]:
        with _errors():
            target = service().user(_actor(), _user_id(user_id))
            service().set_password(_actor(), user_id, _password_hash(security, target.username))
        return changed(user_id)

    @blueprint.delete("/<int:user_id>/lock")
    def unlock(user_id: int) -> dict[str, Any]:
        with _errors():
            service().unlock(_actor(), _user_id(user_id))
        return changed(user_id)

    @blueprint.delete("/<int:user_id>")
    def delete(user_id: int) -> dict[str, Any]:
        with _errors():
            service().delete(_actor(), _user_id(user_id))
        session().commit()
        return DeletedUser(user_id).to_json()

    return blueprint


def _actor() -> Actor:
    return Actor(current_user.id, frozenset(role.name for role in current_user.roles))


def _user_id(user_id: int) -> int:
    # A larger id would make the query fail instead of finding nothing
    if user_id > MAX_ID:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return user_id


def _body() -> dict[str, object]:
    body: Optional[object] = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "body"})
    return body


def _roles(body: dict[str, object]) -> frozenset[RoleName]:
    """A list of role names, empty for none; a name twice counts once."""
    value = body.get("roles")
    if not isinstance(value, list) or not all(isinstance(name, str) and name in RoleName for name in value):
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "roles"})
    return frozenset(RoleName(name) for name in value)


def _password_hash(security: Security, username: str) -> str:
    messages, password = security.password_util.validate(body_value("password", str), is_register=True, username=username)
    if messages:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "password"})
    return hash_password(password)


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except UnknownUserError:
        raise ApiError(404, ErrorCode.NOT_FOUND) from None
    except NotAllowedError:
        raise ApiError(403, ErrorCode.FORBIDDEN) from None
    except UsernameTakenError:
        raise ApiError(409, ErrorCode.NAME_TAKEN, {"parameter": "username"}) from None

