"""Lock an account for a while after too many wrong passwords.

Flask-Security only offers the hooks: it calls track_failed_authn (→ the user_failed_authn signal) on a wrong
password, and WebUser.is_locked() after a correct one. Counting and locking happen here.

The lock ends by itself, so nobody can lock someone else out for good by guessing. While locked, even the right
password gets the same generic failure as a wrong one (see WebUser.is_locked), so guessing on is pointless.
A limit per IP address is left to the reverse proxy (TODO.md, Betrieb).
"""

import logging
from datetime import timedelta
from typing import Any, Final

from flask import Flask
from flask_security import SQLAlchemySessionUserDatastore, user_authenticated, user_failed_authn
from sqlalchemy import func

from achievements_analyser.database.user_models import WebUser

logger = logging.getLogger(__name__)


class LoginLockout:
    DEFAULT_MAX_FAILURES: Final = 5
    DEFAULT_LOCK_DURATION: Final = timedelta(minutes=15)

    def __init__(self, datastore: SQLAlchemySessionUserDatastore,
                max_failures: int = DEFAULT_MAX_FAILURES, lock_duration: timedelta = DEFAULT_LOCK_DURATION) -> None:
        self._datastore = datastore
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
        # Two parallel wrong attempts can both read the same count; one failure more or less does not matter here
        user.failed_login_count += 1
        if user.failed_login_count >= self._max_failures:
            # The database clock, like every stored time (CONVENTIONS.md §11)
            user.locked_until = func.now() + self._lock_duration
            user.failed_login_count = 0
            logger.info("Web user %s locked after %d failed logins", user.id, self._max_failures)
        # Flask-Security commits nothing after a failed login, so this must be committed here
        self._datastore.put(user)
        self._datastore.commit()

    def _on_success(self, _sender: Flask, user: WebUser, **_kwargs: Any) -> None:
        # Only reached after is_locked() said no, so an expired lock is cleared here too
        if user.failed_login_count == 0 and user.locked_until is None:
            return
        user.failed_login_count = 0
        user.locked_until = None
        self._datastore.put(user)
        self._datastore.commit()
