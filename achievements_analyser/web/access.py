"""What every request and response goes through: the login gate, security headers and JSON errors.

Guiding rule: without a login the server reveals as little as possible. Every path under /api answers 401
until the user is logged in, so nobody can find out which API endpoints exist; only the login itself is open.
The frontend (web/frontend.py) is open too: its login page must load before anyone is logged in.
"""

import logging
from typing import Final

from flask import Flask, Response, jsonify, request
from flask_security import current_user, get_request_attr
from werkzeug.exceptions import HTTPException, InternalServerError, Unauthorized

from achievements_analyser.web.frontend import FRONTEND_ENDPOINTS
from achievements_analyser.web.security import API_PREFIX

logger = logging.getLogger(__name__)

# The only API endpoint reachable without a login (Flask-Security's login view)
PUBLIC_API_ENDPOINTS: Final = frozenset({"security.login"})

# On every response
SECURITY_HEADERS: Final = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
# Everywhere except on the frontend's own files, which set their own (web/frontend.py): the API only sends
# JSON, nothing may be loaded, run or framed from it, and nothing may be cached
API_HEADERS: Final = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}
# Only sent over HTTPS (secure cookies): the browser then refuses plain HTTP to this host for a year
HSTS_HEADER: Final = ("Strict-Transport-Security", "max-age=31536000; includeSubDomains")


def init_access(app: Flask, secure_cookies: bool) -> None:
    """Register the login gate, the security headers and the JSON error handlers on the app."""

    @app.before_request
    def require_session_login() -> Response | None:
        # Runs before Flask raises the routing 404, so unknown API paths get the same 401 as known ones
        if _is_public() or _logged_in_by_session():
            return None
        return error_response(Unauthorized())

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
        return error_response(error)

    @app.errorhandler(InternalServerError)
    def handle_internal_error(error: InternalServerError) -> Response:
        # Logged with the traceback for us, but the client only learns that something went wrong
        logger.error("Unhandled error in %s", request.endpoint, exc_info=error.original_exception or error)
        return error_response(InternalServerError())


def error_response(error: HTTPException) -> Response:
    """An error in the same shape as Flask-Security's, so the frontend handles a single format.

    Only the generic name of the status ("Not Found"), never the exception's description or anything internal.
    """
    code = error.code or 500
    response = jsonify({"meta": {"code": code}, "response": {"errors": [error.name]}})
    response.status_code = code
    return response


def _is_public() -> bool:
    if request.endpoint in PUBLIC_API_ENDPOINTS:
        return True
    # The frontend's catch-all route also matches unknown API paths; those must stay behind the login
    in_api = request.path == API_PREFIX or request.path.startswith(f"{API_PREFIX}/")
    return request.endpoint in FRONTEND_ENDPOINTS and not in_api


def _logged_in_by_session() -> bool:
    # Flask-Security also loads users from auth tokens; only a session login counts here
    return bool(current_user.is_authenticated) and get_request_attr("fs_authn_via") == "session"
