"""The logged-in user's own account and the player accounts they linked (CONVENTIONS.md §12).

    GET    /api/me                       → {"username": "...", "roles": ["admin", ...], "accounts": [<linked>, ...]}
    POST   /api/me/accounts              {"account_id": 5}      link a player account (201, 200 if already linked)
    PATCH  /api/me/accounts/<id>         {"is_main": true}      make it the main account (false: no main account)
    DELETE /api/me/accounts/<id>                                unlink it
        each answers with the linked accounts afterwards, like "accounts" in GET /api/me

A linked account: {"account_id", "platform", "external_id", "name", "display_name", "avatar_url", "is_main"}, in the order
they were linked. A link proves nothing and grants no rights (linked_accounts.py has the rules).

The writing endpoints need the CSRF token like every other one (web/security.py): @auth_required checks it.
An unknown or unlinked account answers 404 not_found, a missing or invalid value 400 invalid_parameter.

Login, logout, change password and change username are Flask-Security's endpoints under /api/auth (web/security.py).
Not to be confused with web/player_accounts.py: that one is about the tracked player accounts themselves.
"""

from collections.abc import Callable
from typing import Optional, cast

from flask import Blueprint, Response, jsonify, request
from flask_security import auth_required, current_user
from sqlalchemy.orm import Session

from achievements_analyser.database.linked_account_repository import LinkedAccountRepository
from achievements_analyser.linked_account_dto import LinkedAccount
from achievements_analyser.linked_accounts import AccountNotLinkedError, LinkedAccountService, UnknownAccountError
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import MAX_ID
from achievements_analyser.web.security import API_PREFIX


def account_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("account", __name__, url_prefix=API_PREFIX)

    def service() -> LinkedAccountService:
        return LinkedAccountService(LinkedAccountRepository(session()))

    def linked_json() -> Response:
        return jsonify([_linked_json(account) for account in service().linked_accounts(_web_user_id())])

    @blueprint.get("/me")
    @auth_required("session")
    def me() -> Response:
        """Who is logged in. The frontend uses it to find out whether its session is still valid."""
        return jsonify(
            username=current_user.username,
            roles=sorted(role.name for role in current_user.roles),
            accounts=[_linked_json(account) for account in service().linked_accounts(_web_user_id())],
        )

    @blueprint.post("/me/accounts")
    @auth_required("session")
    def link() -> tuple[Response, int]:
        account_id = _body_value("account_id", int)
        if not 0 < account_id <= MAX_ID:
            raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "account_id"})
        try:
            created = service().link(_web_user_id(), account_id)
        except UnknownAccountError:
            raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "account_id"}) from None
        session().commit()
        return linked_json(), 201 if created else 200

    @blueprint.patch("/me/accounts/<int:account_id>")
    @auth_required("session")
    def update(account_id: int) -> Response:
        is_main = _body_value("is_main", bool)
        try:
            service().set_main(_web_user_id(), _linked_id(account_id), is_main)
        except AccountNotLinkedError:
            raise ApiError(404, ErrorCode.NOT_FOUND) from None
        session().commit()
        return linked_json()

    @blueprint.delete("/me/accounts/<int:account_id>")
    @auth_required("session")
    def unlink(account_id: int) -> Response:
        try:
            service().unlink(_web_user_id(), _linked_id(account_id))
        except AccountNotLinkedError:
            raise ApiError(404, ErrorCode.NOT_FOUND) from None
        session().commit()
        return linked_json()

    return blueprint


def _web_user_id() -> int:
    return current_user.id


def _linked_id(account_id: int) -> int:
    # A larger id would make the query fail instead of finding nothing; it cannot be linked anyway
    if account_id > MAX_ID:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return account_id


def _body_value[T: (int, bool)](name: str, kind: type[T]) -> T:
    """A value of the JSON body. 400 invalid_parameter if the body or the value is missing or of another type."""
    body: Optional[object] = request.get_json(silent=True)
    value = body.get(name) if isinstance(body, dict) else None
    # bool is a subclass of int in Python, but true is no account id
    if type(value) is not kind:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": name})
    return cast(T, value)


def _linked_json(account: LinkedAccount) -> dict[str, object]:
    return {
        "account_id": account.id,
        "platform": account.platform.value,
        "external_id": account.external_id,
        "name": account.name,
        "display_name": account.display_name,
        "avatar_url": account.avatar_url,
        "is_main": account.is_main,
    }
