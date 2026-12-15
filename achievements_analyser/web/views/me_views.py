"""The logged-in user's own account and the player accounts they linked; the rules are in services/linked_account_service.py.

Login, logout, change password and change username are Flask-Security's endpoints under /api/auth (web/auth/security.py).
Not to be confused with web/views/accounts_views.py, the tracked player accounts themselves.
"""

from collections.abc import Callable
from typing import Any

from flask import Blueprint
from flask_security import auth_required, current_user
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.me_dto import Freshness, Me
from achievements_analyser.core.user_enums import RoleName
from achievements_analyser.database.repositories.linked_account_repository import LinkedAccountRepository
from achievements_analyser.services.linked_account_service import (
    AccountNotLinkedError,
    LinkedAccountService,
    UnknownAccountError,
)
from achievements_analyser.web.auth.security import fresh_seconds
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import MAX_ID, body_value
from achievements_analyser.web.paths import API_PREFIX


def me_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("me", __name__, url_prefix=API_PREFIX)

    def service() -> LinkedAccountService:
        return LinkedAccountService(LinkedAccountRepository(session()))

    def linked_json() -> list[dict[str, Any]]:
        """The linked accounts, as every write answers."""
        return [account.to_json() for account in service().linked_accounts(_web_user_id())]

    @blueprint.get("/me")
    @auth_required("session")
    def me() -> dict[str, Any]:
        return Me(
            username=current_user.username,
            roles=sorted(RoleName(role.name) for role in current_user.roles),
            accounts=service().linked_accounts(_web_user_id()),
        ).to_json()

    @blueprint.get("/me/freshness")
    @auth_required("session")
    def freshness() -> dict[str, Any]:
        return Freshness(fresh_seconds()).to_json()

    @blueprint.post("/me/accounts")
    @auth_required("session")
    def link() -> tuple[list[dict[str, Any]], int]:
        account_id = body_value("account_id", int)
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
    def update(account_id: int) -> list[dict[str, Any]]:
        is_main = body_value("is_main", bool)
        try:
            service().set_main(_web_user_id(), _linked_id(account_id), is_main)
        except AccountNotLinkedError:
            raise ApiError(404, ErrorCode.NOT_FOUND) from None
        session().commit()
        return linked_json()

    @blueprint.delete("/me/accounts/<int:account_id>")
    @auth_required("session")
    def unlink(account_id: int) -> list[dict[str, Any]]:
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

