"""Login and session security: the Flask-Security configuration and its setup on the app.

Guiding rule: without a login the server reveals as little as possible. Only username + password with a
session cookie; no registration, no password reset, no email, no auth tokens, no remember-me cookie.
"""

from datetime import timedelta
from typing import Any, Final

from flask import Flask, Request
from flask_security import LoginForm, Security, SQLAlchemySessionUserDatastore, uia_username_mapper
from flask_wtf import CSRFProtect

from achievements_analyser.settings import WebSettings

# Everything under it needs a login (except the login itself); everything else is the frontend (web/access.py)
API_PREFIX: Final = "/api"
# URL prefix of all Flask-Security endpoints (login, logout, change password, change username)
AUTH_URL_PREFIX: Final = f"{API_PREFIX}/auth"


class SessionOnlyLoginForm(LoginForm):
    """The login form without its "remember me" field.

    With the field a client could ask for a remember cookie that keeps it logged in for a year.
    Setting an inherited WTForms field to None removes it; the login view then falls back to
    SECURITY_DEFAULT_REMEMBER_ME, which is False.
    """

    remember = None  # pyright: ignore[reportIncompatibleVariableOverride, reportAssignmentType]


def security_config(settings: WebSettings) -> dict[str, Any]:
    """Flask and Flask-Security settings. Read by Flask-Security when Security(app) is set up."""
    return {
        "SECRET_KEY": settings.secret_key,
        "SECURITY_PASSWORD_SALT": settings.password_salt,
        # Nobody needs to send more than a small JSON object. Without a limit Flask reads any body into memory, even
        # at the login. A view that needs more one day can raise it for itself (request.max_content_length).
        "MAX_CONTENT_LENGTH": 64 * 1024,
        # Identity: username only, case-insensitive like the unique index on lower(username)
        "SECURITY_USERNAME_ENABLE": True,
        "SECURITY_USER_IDENTITY_ATTRIBUTES": [{"username": {"mapper": uia_username_mapper, "case_insensitive": True}}],
        # Accounts are created by an admin; no mail server, so nothing that sends mail
        "SECURITY_REGISTERABLE": False,
        "SECURITY_RECOVERABLE": False,
        "SECURITY_CONFIRMABLE": False,
        "SECURITY_CHANGEABLE": True,
        "SECURITY_SEND_PASSWORD_CHANGE_EMAIL": False,
        # Change username asks for no password: it needs a fresh login (SECURITY_FRESHNESS, 24 hours by default),
        # and every session ends after 12 hours anyway. Same rules as for new names (4–32 letters or digits).
        "SECURITY_CHANGE_USERNAME": True,
        "SECURITY_SEND_USERNAME_CHANGE_EMAIL": False,
        # No IP addresses or login times stored
        "SECURITY_TRACKABLE": False,
        # Same answer for an unknown user, a wrong password, a locked or a deactivated account
        "SECURITY_RETURN_GENERIC_RESPONSES": True,
        "SECURITY_PASSWORD_HASH": "argon2",
        # NIST SP 800-63B for logins with a password as the only factor. No check against "Pwned Passwords":
        # that would send (part of) a hash to an outside service
        "SECURITY_PASSWORD_LENGTH_MIN": 15,
        # Session cookie only. Otherwise Flask-Security also accepts auth tokens from a header or the URL
        "SECURITY_API_ENABLED_METHODS": ["session"],
        "SECURITY_URL_PREFIX": AUTH_URL_PREFIX,
        "SECURITY_FLASH_MESSAGES": False,
        # No route for Flask-Security's static files (/fs-static)
        "SECURITY_STATIC_FOLDER": None,
        "SECURITY_DEFAULT_REMEMBER_ME": False,
        # Session cookie. The __Host- prefix makes browsers refuse it unless Secure, without a Domain, on path /
        "PERMANENT_SESSION_LIFETIME": timedelta(hours=12),
        "SESSION_COOKIE_NAME": "__Host-session" if settings.secure_cookies else "session",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Strict",
        "SESSION_COOKIE_SECURE": settings.secure_cookies,
        # CSRF for a single-page app: the token comes in the XSRF-TOKEN cookie (GET /api/auth/login sets it),
        # the frontend sends it back in the X-XSRF-Token header.
        "SECURITY_CSRF_PROTECT_MECHANISMS": ["session"],
        # The login needs the token too: otherwise another site could log the browser into an attacker's account
        "SECURITY_CSRF_IGNORE_UNAUTH_ENDPOINTS": False,
        "SECURITY_CSRF_COOKIE_NAME": "XSRF-TOKEN",
        "SECURITY_CSRF_COOKIE": {"samesite": "Strict", "httponly": False, "secure": settings.secure_cookies},
        # Not Flask-WTF's own check before every request: it would run before the login gate and answer 400 instead of
        # 401 for paths that exist. web/access.py checks the token right after the login gate instead.
        "WTF_CSRF_CHECK_DEFAULT": False,
        # The token lives as long as the session instead of expiring after an hour
        "WTF_CSRF_TIME_LIMIT": None,
    }


def init_security(app: Flask, datastore: SQLAlchemySessionUserDatastore) -> Security:
    """Set up Flask-Security on the app. app.config must already hold security_config()."""
    CSRFProtect(app)
    security = Security(app, datastore, login_form=SessionOnlyLoginForm)
    # Always answer in JSON, never with Flask-Security's HTML forms: the frontend is a separate JS app
    security.want_json(_always_json)
    return security


def _always_json(_request: Request) -> bool:
    return True
