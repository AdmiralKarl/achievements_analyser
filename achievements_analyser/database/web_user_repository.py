"""Database access for the web users beyond what Flask-Security's datastore does (database/user_models.py)."""

from datetime import timedelta

from sqlalchemy import case, func, or_, update
from sqlalchemy.orm import Session

from achievements_analyser.database.user_models import WebUser


class WebUserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def count_failed_login(self, user_id: int, max_failures: int, lock_duration: timedelta) -> bool:
        """Count one wrong password; the one that reaches max_failures locks the user and starts the count over.

        Counted by the database in one statement: parallel attempts wait for each other's row lock, so none is lost.
        A count computed in Python would read the same value in all of them, because the slow password check lies
        between reading and writing. While the user is locked nothing is counted, so guessing cannot extend the lock.
        Returns whether this failure locked the user. Not committed.
        """
        reached = WebUser.failed_login_count + 1 >= max_failures
        count = self._session.scalars(
            update(WebUser)
            .where(WebUser.id == user_id, or_(WebUser.locked_until.is_(None), WebUser.locked_until <= func.now()))
            .values(
                failed_login_count=case((reached, 0), else_=WebUser.failed_login_count + 1),
                # The database clock, like every stored time (CONVENTIONS.md §11)
                locked_until=case((reached, func.now() + lock_duration), else_=WebUser.locked_until),
            )
            .returning(WebUser.failed_login_count)
        ).one_or_none()
        # None: locked already, nothing counted. Only a lock sets the count back to 0, every other failure counts up.
        return count == 0
