"""Logging of the web app, worker and beat: lines of text on stdout, where Docker collects them."""

import logging
import sys
import time
from collections.abc import Iterator
from typing import Final, Optional

# Marks our handler, so a second call replaces it instead of writing every line twice
HANDLER_NAME: Final = "achievements_analyser"


class LogFormatter(logging.Formatter):
    """Time in UTC, and without the DETAIL of PostgreSQL errors: it holds values of the row, e.g. a password hash.

    hide_parameters (database/connection.py) only keeps SQLAlchemy's own copy of the values out.
    """

    # e.g. 2026-12-13T17:50:01.123Z INFO ForkPoolWorker-2 achievements_analyser.services.account_sync_service: ...
    FORMAT: Final = "%(asctime)s.%(msecs)03dZ %(levelname)s %(processName)s %(name)s: %(message)s"
    DATE_FORMAT: Final = "%Y-%m-%dT%H:%M:%S"
    HIDDEN: Final = "(hidden)"

    converter = time.gmtime

    def __init__(self) -> None:
        super().__init__(self.FORMAT, self.DATE_FORMAT)

    def format(self, record: logging.LogRecord) -> str:
        # The whole line, not formatException: another handler may have cached the traceback in record.exc_text
        text = super().format(record)
        if record.exc_info:
            for detail in self._details(record.exc_info[1]):
                # Also as repr() writes it, e.g. Celery's "Task ... raised unexpected: UniqueViolation('...')"
                text = text.replace(detail, self.HIDDEN).replace(repr(detail)[1:-1], self.HIDDEN)
        return text

    @staticmethod
    def _details(error: Optional[BaseException]) -> Iterator[str]:
        """The DETAIL of every psycopg error in the chain; SQLAlchemy raises its own error from it."""
        seen: set[int] = set()
        while error is not None and id(error) not in seen:
            seen.add(id(error))
            # Duck typing: psycopg.Error.diag, which only a real server fills in
            detail = getattr(getattr(error, "diag", None), "message_detail", None)
            if isinstance(detail, str) and detail:
                yield detail
            error = error.__cause__ or error.__context__


def configure_logging(level: str) -> None:
    """Send every logger without a handler of its own through the root logger to stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.set_name(HANDLER_NAME)
    handler.setFormatter(LogFormatter())
    root = logging.getLogger()
    for old in [old for old in root.handlers if old.get_name() == HANDLER_NAME]:
        root.removeHandler(old)
    root.addHandler(handler)
    root.setLevel(level)
