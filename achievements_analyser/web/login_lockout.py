"""Lock an account for a while after too many wrong passwords.

Flask-Security only offers the hooks: it calls track_failed_authn (→ the user_failed_authn signal) on a wrong
password, and WebUser.is_locked() after a correct one. Counting and locking happen here. Entering the password again
(verify) and changing it count the same way and are refused while locked (web/security.py).

While locked, even the right password gets the same generic failure as a wrong one (see WebUser.is_locked), so
guessing on is pointless. Wrong passwords during a lock are not counted, so they cannot extend it.

Still, whoever knows a username can lock that account again every 15 minutes with 5 wrong passwords; sessions that
are logged in already go on. Growing wait times per account and IP address are to be decided before a public version,
a limit per IP address is left to the reverse proxy (both in TODO.md, Docker und Betrieb).
"""

import logging
from collections.abc import Callable
from datetime import timedelta
from typing import Any, Final

from flask import Flask
from flask_security import user_authenticated, user_failed_authn
from sqlalchemy.orm import Session

from achievements_analyser.database.user_models import WebUser
from achievements_analyser.database.web_user_repository import WebUserRepository

logger = logging.getLogger(__name__)


class LoginLockout:
    DEFAULT_MAX_FAILURES: Final = 5
    DEFAULT_LOCK_DURATION: Final = timedelta(minutes=15)

    def __init__(self, session: Callable[[], Session],
                max_failures: int = DEFAULT_MAX_FAILURES, lock_duration: timedelta = DEFAULT_LOCK_DURATION) -> None:
        """`session` returns the database session of the current request (the app's scoped_session)."""
        self._session = session
        self._max_failures = max_failures
        self._lock_duration = lock_duration

    def connect(self, app: Flask) -> None:
        """Listen to Flask-Security's login signals of this app.

        Blinker keeps receivers only as weak references, so the app holds this object in app.extensions;
        the receivers then live exactly as long as the app.
        """
        app.extensions["login_lockout"] = self
        user_failed_authn.connect(self._on_failure, sender=app)
        user_authenticated.connect(self._on_success, sender=app)

    def _on_failure(self, _sender: Flask, user: WebUser, **_kwargs: Any) -> None:
        session = self._session()
        if WebUserRepository(session).count_failed_login(user.id, self._max_failures, self._lock_duration):
            logger.info("Web user %s locked after %d failed logins", user.id, self._max_failures)
        # Flask-Security commits nothing after a failed login, so this must be committed here
        session.commit()

    def _on_success(self, _sender: Flask, user: WebUser, **_kwargs: Any) -> None:
        # Only reached after is_locked() said no, so an expired lock is cleared here too
        if user.failed_login_count == 0 and user.locked_until is None:
            return
        user.failed_login_count = 0
        user.locked_until = None
        # The user was loaded in this request's session, so committing it writes the change
        self._session().commit()
