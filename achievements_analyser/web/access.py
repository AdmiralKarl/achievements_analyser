"""What every request and response goes through: the login gate, security headers and JSON errors.

Guiding rule: without a login the server reveals as little as possible. Every path answers 401 until the
user is logged in, so nobody can find out which endpoints exist; only the login itself is open.
"""

import logging
from typing import Final

from flask import Flask, Response, jsonify, request
from flask_security import current_user, get_request_attr
from werkzeug.exceptions import HTTPException, InternalServerError, Unauthorized

logger = logging.getLogger(__name__)

# The only endpoint reachable without a login (Flask-Security's login view)
PUBLIC_ENDPOINTS: Final = frozenset({"security.login"})

# The API only sends JSON: nothing may be loaded, run or framed from it, and nothing may be cached
SECURITY_HEADERS: Final = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
# Only sent over HTTPS (secure cookies): the browser then refuses plain HTTP to this host for a year
HSTS_HEADER: Final = ("Strict-Transport-Security", "max-age=31536000; includeSubDomains")


def init_access(app: Flask, secure_cookies: bool) -> None:
    """Register the login gate, the security headers and the JSON error handlers on the app."""

    @app.before_request
    def require_session_login() -> Response | None:
        # Runs before Flask raises the routing 404, so unknown paths get the same 401 as known ones
        if request.endpoint in PUBLIC_ENDPOINTS or _logged_in_by_session():
            return None
        return error_response(Unauthorized())

    @app.after_request
    def add_security_headers(response: Response) -> Response:
        response.headers.update(SECURITY_HEADERS)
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


def _logged_in_by_session() -> bool:
    # Flask-Security also loads users from auth tokens; only a session login counts here
    return bool(current_user.is_authenticated) and get_request_attr("fs_authn_via") == "session"
