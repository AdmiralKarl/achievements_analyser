"""Security headers on every response."""

from typing import Final

from flask import Flask, Response, request

from achievements_analyser.web.views.frontend_views import FRONTEND_ENDPOINTS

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


def init_security_headers(app: Flask, secure_cookies: bool) -> None:
    """Register the security headers on the app."""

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
