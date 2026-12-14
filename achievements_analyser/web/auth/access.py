"""What every request and response goes through: the login gate, the CSRF check, security headers and JSON errors.

Guiding rule: without a login the server reveals as little as possible. Every path under /api answers 401
until the user is logged in, so nobody can find out which API endpoints exist; only the login itself is open.
The frontend (web/views/frontend_views.py) is open too: its login page must load before anyone is logged in.

The CSRF token of every writing request (POST, PUT, PATCH, DELETE) is checked here too, after the login gate, so no
endpoint can forget it. Only the login checks its own token (Flask-Security, SECURITY_CSRF_IGNORE_UNAUTH_ENDPOINTS).
"""

import logging
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Optional

from flask import Flask, Response, jsonify, request
from flask_security import current_user, get_request_attr
from flask_wtf import CSRFProtect
from werkzeug.exceptions import HTTPException, InternalServerError
from werkzeug.http import HTTP_STATUS_CODES

from achievements_analyser.database.models.user_models import RoleName
from achievements_analyser.web.auth.security import API_PREFIX
from achievements_analyser.web.errors import ApiError, ErrorCode, code_for_status
from achievements_analyser.web.views.frontend_views import FRONTEND_ENDPOINTS

logger = logging.getLogger(__name__)

# The only API endpoint reachable without a login (Flask-Security's login view)
PUBLIC_API_ENDPOINTS: Final = frozenset({"security.login"})

# On every response
SECURITY_HEADERS: Final = {
    "X-Content-Type-Options": "nosniff",
    # Other sites learn nothing, but our own requests must carry it: over HTTPS, Flask-WTF's CSRF check wants to see
    # a referrer of this host besides the token (WTF_CSRF_SSL_STRICT)
    "Referrer-Policy": "same-origin",
}
# Everywhere except on the frontend's own files, which set their own (web/views/frontend_views.py): the API only sends
# JSON, nothing may be loaded, run or framed from it, and nothing may be cached
API_HEADERS: Final = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}
# Only sent over HTTPS (secure cookies): the browser then refuses plain HTTP to this host for a year
HSTS_HEADER: Final = ("Strict-Transport-Security", "max-age=31536000; includeSubDomains")


class Access(StrEnum):
    """Who may call an endpoint."""

    PUBLIC = "PUBLIC"  # no login
    USER = "USER"  # logged in, no role needed
    USER_MANAGER = "USER_MANAGER"
    QUEUE_MANAGER = "QUEUE_MANAGER"

    @property
    def role(self) -> Optional[RoleName]:
        """The role it needs besides admin; None: no role needed."""
        match self:
            case Access.USER_MANAGER:
                return RoleName.USER_MANAGER
            case Access.QUEUE_MANAGER:
                return RoleName.QUEUE_MANAGER
            case _:
                return None

    def allows(self, roles: Collection[str]) -> bool:
        """Whether a logged-in user with these roles may call an endpoint with this access."""
        # admin passes every role check (CONVENTIONS.md §11)
        return self.role is None or self.role in roles or RoleName.ADMIN in roles


ROLE_BLUEPRINTS: Final[Mapping[str, Access]] = MappingProxyType({
    "admin_users": Access.USER_MANAGER,
    "queue": Access.QUEUE_MANAGER,
})


@dataclass(frozen=True)
class RouteAccess:
    rule: str  # as Flask writes it, e.g. /api/games/<int:app_id>
    method: str
    access: Access


def endpoint_access(endpoint: Optional[str]) -> Access:
    """Who may call an endpoint. The login gate asks here too, so a list made with it shows what really applies.

    None (no route matches) needs a login like everything that is not explicitly public.
    """
    if endpoint in PUBLIC_API_ENDPOINTS or endpoint in FRONTEND_ENDPOINTS:
        return Access.PUBLIC
    blueprint = endpoint.rpartition(".")[0] if endpoint else ""
    return ROLE_BLUEPRINTS.get(blueprint, Access.USER)


def current_roles() -> set[str]:
    """The role names of the logged-in user."""
    return {role.name for role in current_user.roles}


def is_admin() -> bool:
    """For endpoints that show admin more than the others, e.g. the stored data of private accounts."""
    return RoleName.ADMIN in current_roles()


def route_access(app: Flask) -> list[RouteAccess]:
    """Every route of the app, one entry per method, sorted by path. Without HEAD and OPTIONS, which Flask adds itself."""
    routes = [
        RouteAccess(rule.rule, method, endpoint_access(rule.endpoint))
        for rule in app.url_map.iter_rules()
        for method in (rule.methods or set()) - {"HEAD", "OPTIONS"}
    ]
    return sorted(routes, key=lambda route: (route.rule, route.method))


def init_access(app: Flask, secure_cookies: bool) -> None:
    """Register the login gate, the CSRF check, the security headers and the JSON error handlers on the app.

    Needs Flask-WTF's CSRFProtect on the app (web/auth/security.py, init_security).
    """
    csrf: CSRFProtect = app.extensions["csrf"]

    @app.before_request
    def require_session_login() -> Response | None:
        # Runs before Flask raises the routing 404, so unknown API paths get the same 401 as known ones
        if _is_public():
            return None
        if not _logged_in_by_session():
            return error_response(401)
        if not endpoint_access(request.endpoint).allows(current_roles()):
            return error_response(403)
        # Only after the login gate: without a login a missing token must not tell that a path exists.
        # Ignores reading methods; raises CSRFError (400) for a missing or wrong token.
        csrf.protect()
        return None

    @app.after_request
    def add_security_headers(response: Response) -> Response:
        response.headers.update(SECURITY_HEADERS)
        if request.endpoint in FRONTEND_ENDPOINTS:
            # Kept if the view set them; an error from a frontend route (e.g. 404) gets the API's
            for name, value in API_HEADERS.items():
                response.headers.setdefault(name, value)
        else:
            response.headers.update(API_HEADERS)
        if secure_cookies:
            response.headers[HSTS_HEADER[0]] = HSTS_HEADER[1]
        return response

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException) -> Response:
        return error_response(error.code or 500)

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError) -> Response:
        return error_response(error.status, error.code, error.details)

    @app.errorhandler(InternalServerError)
    def handle_internal_error(error: InternalServerError) -> Response:
        # Logged with the traceback for us, but the client only learns that something went wrong
        logger.error("Unhandled error in %s", request.endpoint, exc_info=error.original_exception or error)
        return error_response(500)


def error_response(status: int, code: Optional[ErrorCode] = None, details: Optional[Mapping[str, str]] = None) -> Response:
    """An error in the shape of Flask-Security's, plus a machine-readable code (CONVENTIONS.md §12).

    Only the generic name of the status ("Not Found"), never an exception's description or anything internal.
    Without a code, the general one of the status is used.
    """
    body = {
        "errors": [HTTP_STATUS_CODES.get(status, "Unknown Error")],
        "code": code or code_for_status(status),
        "details": dict(details or {}),
    }
    response = jsonify({"meta": {"code": status}, "response": body})
    response.status_code = status
    return response


def _is_public() -> bool:
    # The frontend's catch-all route also matches unknown API paths; those must stay behind the login
    in_api = request.path == API_PREFIX or request.path.startswith(f"{API_PREFIX}/")
    if in_api and request.endpoint in FRONTEND_ENDPOINTS:
        return False
    return endpoint_access(request.endpoint) is Access.PUBLIC


def _logged_in_by_session() -> bool:
    # Flask-Security also loads users from auth tokens; only a session login counts here
    return bool(current_user.is_authenticated) and get_request_attr("fs_authn_via") == "session"
