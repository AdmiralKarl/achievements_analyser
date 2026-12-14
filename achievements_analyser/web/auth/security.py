"""Login and session security: the Flask-Security configuration and its setup on the app.

Guiding rule: without a login the server reveals as little as possible. Only username + password with a
session cookie; no registration, no password reset, no email, no auth tokens, no remember-me cookie.
"""

import re
import time
import unicodedata
from datetime import timedelta
from typing import Any, Final, NoReturn, Optional

from flask import Flask, Request, current_app
from flask_login import user_logged_out
from flask_security import (
    ChangePasswordForm,
    ChangeUsernameForm,
    LoginForm,
    PasswordUtil,
    Security,
    SQLAlchemySessionUserDatastore,
    UsernameUtil,
    VerifyForm,
    check_and_update_authn_fresh,
    current_user,
    get_request_attr,
    uia_username_mapper,
)
from flask_security.utils import get_message
from flask_wtf import CSRFProtect

from achievements_analyser.database.repositories.web_user_repository import WebUserRepository
from achievements_analyser.settings import WebEnv
from achievements_analyser.web.errors import ApiError, ErrorCode

# Everything under it needs a login (except the login itself); everything else is the frontend (web/auth/access.py)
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


class LockAwareVerifyForm(VerifyForm):
    """Entering the password again (POST /api/auth/verify), refused while the user is locked.

    Flask-Security counts wrong passwords here, but never checks the lock: with an open or stolen session the password
    could be guessed on without limit.
    """

    def validate(self, **kwargs: Any) -> bool:
        _refuse_if_locked(self.user.is_locked())
        return super().validate(**kwargs)


class LockAwareChangePasswordForm(ChangePasswordForm):
    """Changing the own password (POST /api/auth/change): a wrong current password counts as at the login.

    Flask-Security neither counts it nor checks the lock here.
    """

    def validate(self, **kwargs: Any) -> bool:
        _refuse_if_locked(current_user.is_locked())
        if super().validate(**kwargs):
            return True
        # The parent tells a wrong current password only by this message; empty fields or a weak new one count not.
        # Called through the proxy, the method is still bound to the user itself, which then goes to the signal.
        if get_message("INVALID_PASSWORD")[0] in self.password.errors:
            current_user.track_failed_authn("password")
        return False


class LatinUsernameUtil(UsernameUtil):
    """Usernames of Latin letters (with umlauts and accents), digits and _ - ., starting and ending with a letter or digit.

    NFKC comes first, so e.g. fullwidth letters become the plain ones and then meet the unique index. Flask-Security's
    own class allows the letters and digits of every script, which makes names that only look alike.
    """

    MIN_LENGTH: Final = 4
    MAX_LENGTH: Final = 32
    # Latin-1 Supplement, Latin Extended-A and -B, Latin Extended Additional; without the click letters and the
    # "two with stroke" of Extended-B, which look like | ! and 2. Same rule in frontend/src/accountRules.ts.
    LETTERS: Final = "A-Za-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u01ba\u01bc-\u01bf\u01c4-\u024f\u1e00-\u1eff"
    PATTERN: Final = re.compile(f"[{LETTERS}0-9](?:[{LETTERS}0-9_.-]*[{LETTERS}0-9])?")
    NOT_ALLOWED: Final = (
        "Username can contain only Latin letters, digits, _ - and ., and must start and end with a letter or digit"
    )

    def normalize(self, username: str) -> Optional[str]:
        """For the login: no check, so a name from before a rule change still finds its user."""
        return unicodedata.normalize("NFKC", username.strip()) or None

    def validate(self, username: str) -> tuple[Optional[str], Optional[str]]:
        """(message, normalized name); the message is None if the name is valid. Empty input gives (None, None)."""
        name = self.normalize(username)
        if name is None:
            return None, None
        if not self.MIN_LENGTH <= len(name) <= self.MAX_LENGTH:
            return get_message("USERNAME_INVALID_LENGTH", min=self.MIN_LENGTH, max=self.MAX_LENGTH)[0], name
        if not self.PATTERN.fullmatch(name):
            return self.NOT_ALLOWED, None
        return None, name


class LengthMessagePasswordUtil(PasswordUtil):
    """Flask-Security's password rules, with an own message for a password that is too long.

    Flask-Security allows at most 128 characters, fixed, but its message names only the minimum length. Counted after
    the normalization (SECURITY_PASSWORD_NORMALIZE_FORM), so e.g. Ö counts as two. Same rule in
    frontend/src/accountRules.ts.
    """

    MAX_LENGTH: Final = 128
    TOO_LONG: Final = (
        f"Password must be at most {MAX_LENGTH} characters; accented letters and some symbols count as two or more"
    )

    def validate(self, password: str, is_register: bool, **kwargs: Any) -> tuple[Optional[list[str]], str]:
        normalized = self.normalize(password)
        if len(normalized) > self.MAX_LENGTH:
            return [self.TOO_LONG], normalized
        return super().validate(password, is_register, **kwargs)


class RaceSafeChangeUsernameForm(ChangeUsernameForm):
    """Changing the own username (POST /api/auth/change-username): a name taken meanwhile gives 409 name_taken.

    Flask-Security checks that the name is free and saves it at the end of the request; if two users take the same
    name at once, the unique index refuses the second at the commit, with a 500 and the name in the log. So the new name
    is written here, in a savepoint, before the view saves it once more.
    """

    def validate(self, extra_validators: Any = None) -> bool:
        if not super().validate(extra_validators):
            return False
        datastore: SQLAlchemySessionUserDatastore = current_app.extensions["security"].datastore
        # datastore.db is Flask-Security's wrapper around the session, not the session itself
        if not WebUserRepository(datastore.db.session).rename(current_user.id, self.username.data):
            raise ApiError(409, ErrorCode.NAME_TAKEN, {"parameter": "username"})
        return True


def _refuse_if_locked(locked: bool) -> None:
    # Before the password is checked: during a lock nothing is counted anyway (web/auth/login_lockout.py). Unlike the login
    # this may tell that the account is locked: whoever gets here is logged in already.
    if locked:
        raise ApiError(429, ErrorCode.TOO_MANY_ATTEMPTS)


def security_config(web_env: WebEnv, freshness: timedelta) -> dict[str, Any]:
    """Flask and Flask-Security settings. Read by Flask-Security when Security(app) is set up.

    `freshness`: how long after the password was entered (login or POST /api/auth/verify) sensitive changes need
    no new prompt.
    """
    return {
        "SECRET_KEY": web_env.secret_key,
        "SECURITY_PASSWORD_SALT": web_env.password_salt,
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
        # Change username needs a fresh login (SECURITY_FRESHNESS below). Same rules as for new names.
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
        # Sensitive changes (change username, the user management) need the password entered within freshness,
        # otherwise the answer is 403 reauth_required and the frontend asks for it (POST /api/auth/verify).
        "SECURITY_FRESHNESS": freshness,
        # No grace period: it would be extended by every fresh request and hold for all endpoints together, so one
        # change would keep the prompt away for far longer than freshness.
        "SECURITY_FRESHNESS_GRACE_PERIOD": timedelta(0),
        # Session cookie only. Otherwise Flask-Security also accepts auth tokens from a header or the URL
        "SECURITY_API_ENABLED_METHODS": ["session"],
        "SECURITY_URL_PREFIX": AUTH_URL_PREFIX,
        "SECURITY_FLASH_MESSAGES": False,
        # No route for Flask-Security's static files (/fs-static)
        "SECURITY_STATIC_FOLDER": None,
        "SECURITY_DEFAULT_REMEMBER_ME": False,
        # Session cookie. The __Host- prefix makes browsers refuse it unless Secure, without a Domain, on path /
        "PERMANENT_SESSION_LIFETIME": timedelta(hours=12),
        "SESSION_COOKIE_NAME": "__Host-session" if web_env.secure_cookies else "session",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Strict",
        "SESSION_COOKIE_SECURE": web_env.secure_cookies,
        # CSRF for a single-page app: the token comes in the XSRF-TOKEN cookie (GET /api/auth/login sets it),
        # the frontend sends it back in the X-XSRF-Token header.
        "SECURITY_CSRF_PROTECT_MECHANISMS": ["session"],
        # The login needs the token too: otherwise another site could log the browser into an attacker's account
        "SECURITY_CSRF_IGNORE_UNAUTH_ENDPOINTS": False,
        "SECURITY_CSRF_COOKIE_NAME": "XSRF-TOKEN",
        "SECURITY_CSRF_COOKIE": {"samesite": "Strict", "httponly": False, "secure": web_env.secure_cookies},
        # Not Flask-WTF's own check before every request: it would run before the login gate and answer 400 instead of
        # 401 for paths that exist. web/auth/access.py checks the token right after the login gate instead.
        "WTF_CSRF_CHECK_DEFAULT": False,
        # The token lives as long as the session instead of expiring after an hour
        "WTF_CSRF_TIME_LIMIT": None,
    }


def init_security(app: Flask, datastore: SQLAlchemySessionUserDatastore) -> Security:
    """Set up Flask-Security on the app. app.config must already hold security_config()."""
    CSRFProtect(app)
    security = Security(
        app,
        datastore,
        login_form=SessionOnlyLoginForm,
        verify_form=LockAwareVerifyForm,
        change_password_form=LockAwareChangePasswordForm,
        change_username_form=RaceSafeChangeUsernameForm,
        username_util_cls=LatinUsernameUtil,
        password_util_cls=LengthMessagePasswordUtil,
    )
    # Always answer in JSON, never with Flask-Security's HTML forms: the frontend is a separate JS app
    security.want_json(_always_json)
    security.reauthn_handler(_reauth_required)
    user_logged_out.connect(_end_every_session, sender=app)
    return security


def _end_every_session(app: Flask, user: Any, **_kwargs: Any) -> None:
    """Logging out ends the user's sessions on every device, also a copied session cookie.

    The cookie carries fs_uniquifier and stays valid until it expires; a new value makes every cookie of the user
    worthless. Flask-Security's logout view commits nothing, so this commits itself.
    """
    if not getattr(user, "is_authenticated", False):
        return
    datastore: SQLAlchemySessionUserDatastore = app.extensions["security"].datastore
    datastore.set_uniquifier(user)
    datastore.commit()


def fresh_seconds() -> int:
    """How many whole seconds the password entered last still counts as fresh (SECURITY_FRESHNESS); 0 if it does not."""
    # Set by Flask-Security from the session: when the password was entered last, in seconds since the epoch
    entered_at = get_request_attr("fs_paa") or 0
    if not entered_at:
        return 0
    freshness: timedelta = current_app.config["SECURITY_FRESHNESS"]
    return max(0, int(entered_at + freshness.total_seconds() - time.time()))


def require_fresh_login() -> None:
    """For our own endpoints what Flask-Security's views check with SECURITY_FRESHNESS."""
    freshness: timedelta = current_app.config["SECURITY_FRESHNESS"]
    if not check_and_update_authn_fresh(freshness, timedelta(0), "session"):
        _reauth_required(freshness, timedelta(0))


def _reauth_required(_within: timedelta, _grace: timedelta) -> NoReturn:
    # Flask-Security would answer 401, and the frontend takes every 401 for an ended session and logs the user out
    raise ApiError(403, ErrorCode.REAUTH_REQUIRED)


def _always_json(_request: Request) -> bool:
    return True
