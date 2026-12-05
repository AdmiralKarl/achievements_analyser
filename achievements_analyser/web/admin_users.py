"""User management (T14). Who may manage whom: user_admin.py.

    GET    /api/admin/users                    {"users": [<user>, ...], "grantable_roles": ["user_manager"]}, by name
    POST   /api/admin/users                    {"username", "password", "role": null | "user_manager"} → <user> (201)
    PATCH  /api/admin/users/<id>               {"role": ...} and/or {"active": false} → <user>
    PUT    /api/admin/users/<id>/password      {"password"} → <user>
    DELETE /api/admin/users/<id>/lock          → <user>
    DELETE /api/admin/users/<id>               → {"user_id"}

<user>: {user_id, username, roles, active, locked_until, created_at, accounts: [{account_id, name}],
groups: [{group_id, name}], not_manageable: null | "admin" | "has_role"}. locked_until is null once the lock has ended.

Every change needs a fresh login (403 reauth_required). 403 forbidden: this user or role is not yours to manage.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Optional

from flask import Blueprint, Response, jsonify, request
from flask_security import Security, current_user, hash_password
from sqlalchemy.orm import Session

from achievements_analyser.database.user_models import RoleName
from achievements_analyser.database.web_user_repository import WebUserRepository
from achievements_analyser.user_admin import (
    Actor,
    NotAllowedError,
    UnknownUserError,
    UserAdminService,
    UsernameTakenError,
    grantable_roles,
)
from achievements_analyser.user_admin_dto import ManagedUser
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import MAX_ID, body_value
from achievements_analyser.web.security import API_PREFIX, require_fresh_login
from achievements_analyser.web.timestamps import utc_iso


def admin_users_blueprint(session: Callable[[], Session], security: Security) -> Blueprint:
    blueprint = Blueprint("admin_users", __name__, url_prefix=f"{API_PREFIX}/admin/users")

    def service() -> UserAdminService:
        return UserAdminService(WebUserRepository(session()))

    def changed(user_id: int) -> Response:
        session().commit()
        return jsonify(_user_json(service().user(_actor(), user_id)))

    @blueprint.before_request
    def changes_need_a_fresh_login() -> None:
        if request.method != "GET":
            require_fresh_login()

    @blueprint.get("")
    def users() -> Response:
        actor = _actor()
        return jsonify(
            users=[_user_json(user) for user in service().users(actor)],
            grantable_roles=grantable_roles(actor.roles),
        )

    @blueprint.post("")
    def create() -> tuple[Response, int]:
        message, username = security.username_util.validate(body_value("username", str))
        if message is not None or username is None:
            raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "username"})
        password_hash = _password_hash(security, username)
        role = _role(_body())
        with _errors():
            user = service().create(_actor(), username, password_hash, role)
        session().commit()
        return jsonify(_user_json(user)), 201

    @blueprint.patch("/<int:user_id>")
    def change(user_id: int) -> Response:
        body = _body()
        if not body.keys() & {"role", "active"}:
            raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "role"})
        with _errors():
            if "role" in body:
                service().set_role(_actor(), _user_id(user_id), _role(body))
            if "active" in body:
                service().set_active(_actor(), _user_id(user_id), body_value("active", bool))
        return changed(user_id)

    @blueprint.put("/<int:user_id>/password")
    def set_password(user_id: int) -> Response:
        with _errors():
            target = service().user(_actor(), _user_id(user_id))
            service().set_password(_actor(), user_id, _password_hash(security, target.user.username))
        return changed(user_id)

    @blueprint.delete("/<int:user_id>/lock")
    def unlock(user_id: int) -> Response:
        with _errors():
            service().unlock(_actor(), _user_id(user_id))
        return changed(user_id)

    @blueprint.delete("/<int:user_id>")
    def delete(user_id: int) -> Response:
        with _errors():
            service().delete(_actor(), _user_id(user_id))
        session().commit()
        return jsonify(user_id=user_id)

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


def _role(body: dict[str, object]) -> Optional[RoleName]:
    if "role" not in body:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "role"})
    value = body["role"]
    if value is None:
        return None
    if not isinstance(value, str) or value not in RoleName:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "role"})
    return RoleName(value)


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


def _user_json(managed: ManagedUser) -> dict[str, object]:
    user = managed.user
    return {
        "user_id": user.user_id,
        "username": user.username,
        "roles": user.roles,
        "active": user.active,
        "locked_until": utc_iso(user.locked_until),
        "created_at": utc_iso(user.created_at),
        "accounts": [{"account_id": account.account_id, "name": account.name} for account in user.accounts],
        "groups": [{"group_id": group.group_id, "name": group.name} for group in user.groups],
        "not_manageable": managed.refusal,
    }
