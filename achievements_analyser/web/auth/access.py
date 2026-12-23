"""The login gate and the CSRF check, which every request goes through, and who may call which endpoint.

Guiding rule: without a login the server reveals as little as possible. Every path under /api answers 401
until the user is logged in, so nobody can find out which API endpoints exist; only the login itself is open.
The frontend (web/views/frontend_views.py) is open too: its login page must load before anyone is logged in.

The CSRF token of every writing request (POST, PUT, PATCH, DELETE) is checked here too, after the login gate, so no
endpoint can forget it. Only the login checks its own token (Flask-Security, SECURITY_CSRF_IGNORE_UNAUTH_ENDPOINTS).
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Optional

from flask import Flask, Response, request
from flask_security import current_user, get_request_attr
from flask_wtf import CSRFProtect

from achievements_analyser.core.user_enums import RoleName
from achievements_analyser.web.errors import error_response
from achievements_analyser.web.paths import API_PREFIX
from achievements_analyser.web.views.frontend_views import FRONTEND_ENDPOINTS

# The only API endpoint reachable without a login (Flask-Security's login view)
PUBLIC_API_ENDPOINTS: Final = frozenset({"security.login"})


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
        # admin passes every role check (docs/conventions.md §11)
        return self.role is None or self.role in roles or RoleName.ADMIN in roles


ROLE_BLUEPRINTS: Final[Mapping[str, Access]] = MappingProxyType({
    "admin_users": Access.USER_MANAGER,
    "admin_queue": Access.QUEUE_MANAGER,
    "admin_available_since": Access.QUEUE_MANAGER,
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


def init_access(app: Flask) -> None:
    """Register the login gate and the CSRF check on the app.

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


def _is_public() -> bool:
    # The frontend's catch-all route also matches unknown API paths; those must stay behind the login
    in_api = request.path == API_PREFIX or request.path.startswith(f"{API_PREFIX}/")
    if in_api and request.endpoint in FRONTEND_ENDPOINTS:
        return False
    return endpoint_access(request.endpoint) is Access.PUBLIC


def _logged_in_by_session() -> bool:
    # Flask-Security also loads users from auth tokens; only a session login counts here
    return bool(current_user.is_authenticated) and get_request_attr("fs_authn_via") == "session"
