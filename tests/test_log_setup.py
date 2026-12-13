import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from celery.signals import setup_logging
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from achievements_analyser.database.connection import create_db_engine
from achievements_analyser.log_setup import HANDLER_NAME, LogFormatter, configure_logging
from achievements_analyser.task_queue.celery_config import create_beat_celery
from tests.task_queue.queue_testing import REDIS_ENV, config_file


@pytest.fixture
def root_logger() -> Iterator[logging.Logger]:
    """The root logger, without our handler and with its old level again after the test."""
    root = logging.getLogger()
    level = root.level
    yield root
    for handler in [handler for handler in root.handlers if handler.get_name() == HANDLER_NAME]:
        root.removeHandler(handler)
    root.setLevel(level)


def _our_handlers(root: logging.Logger) -> list[logging.Handler]:
    return [handler for handler in root.handlers if handler.get_name() == HANDLER_NAME]


def test_lines_go_to_stdout_with_time_in_utc(root_logger: logging.Logger, capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    logging.getLogger("achievements_analyser.example").info("synced %d games", 3)

    assert capsys.readouterr().out.endswith(" INFO MainProcess achievements_analyser.example: synced 3 games\n")
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "message", None, None)
    record.created, record.msecs = 0.0, 5.0
    assert _our_handlers(root_logger)[0].format(record) == "1970-01-01T00:00:00.005Z INFO MainProcess x: message"


def test_level_applies_to_every_logger(root_logger: logging.Logger, capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("WARNING")
    logging.getLogger("achievements_analyser.example").info("not shown")

    assert root_logger.level == logging.WARNING
    assert capsys.readouterr().out == ""


def test_second_call_replaces_the_handler(root_logger: logging.Logger) -> None:
    configure_logging("INFO")
    configure_logging("ERROR")

    assert len(_our_handlers(root_logger)) == 1
    assert root_logger.level == logging.ERROR


def test_celery_sets_up_our_logging_with_the_level_of_its_app(root_logger: logging.Logger, tmp_path: Path) -> None:
    create_beat_celery({**REDIS_ENV, "LOG_LEVEL": "WARNING", **config_file(tmp_path)})

    # What `celery worker` and `celery beat` send at start; -l is ignored
    setup_logging.send(sender=None, loglevel=logging.DEBUG, logfile=None, format="", colorize=False)

    assert len(_our_handlers(root_logger)) == 1
    assert root_logger.level == logging.WARNING


class _FakeDiagnostic:
    def __init__(self, message_detail: str) -> None:
        self.message_detail = message_detail


class _FakePsycopgError(Exception):
    """Like psycopg.Error, whose diag only a real server fills in."""

    def __init__(self, message: str, detail: str) -> None:
        super().__init__(f"{message}\nDETAIL:  {detail}")
        self.diag = _FakeDiagnostic(detail)


class _WrappingError(Exception):
    """Like SQLAlchemy's DBAPIError, which repeats the message of the psycopg error."""


def _record_of(error: BaseException, message: str = "failed") -> logging.LogRecord:
    return logging.LogRecord("x", logging.ERROR, __file__, 1, message, None, (type(error), error, error.__traceback__))


def _raise_wrapped(detail: str) -> None:
    try:
        raise _FakePsycopgError("null value violates not-null constraint", detail)
    except _FakePsycopgError as error:
        raise _WrappingError(str(error)) from error


@pytest.mark.parametrize("detail", ["Failing row contains (1, alice, argon2-hash).", "Failing row contains (argon2\nhash)."])
def test_detail_of_a_postgresql_error_is_hidden_in_the_whole_chain(detail: str) -> None:
    with pytest.raises(_WrappingError) as caught:
        _raise_wrapped(detail)

    line = LogFormatter().format(_record_of(caught.value, f"Task raised unexpected: {caught.value!r}"))

    assert "hash" not in line
    assert "DETAIL:  (hidden)" in line
    assert "null value violates not-null constraint" in line


def test_other_errors_are_logged_unchanged() -> None:
    error = ValueError("Failing row contains nothing secret")

    assert "Failing row contains nothing secret" in LogFormatter().format(_record_of(error))


# Put together at runtime: the traceback quotes the lines of the test, a literal would show up there
PASSWORD_HASH = "-".join(["argon2", "hash"])


@pytest.mark.db
def test_values_from_a_real_postgresql_error_are_hidden(engine: Engine) -> None:
    db_engine = create_db_engine(engine.url)
    with db_engine.connect() as connection, pytest.raises(IntegrityError) as caught:
        # fs_uniquifier is NOT NULL: PostgreSQL reports the whole row, password included
        connection.execute(
            text("INSERT INTO web_user (username, password, active) VALUES ('alice', :password, true)"),
            {"password": PASSWORD_HASH},
        )
    db_engine.dispose()

    line = LogFormatter().format(_record_of(caught.value))

    assert PASSWORD_HASH in str(caught.value)
    assert PASSWORD_HASH not in line
    assert "DETAIL:  (hidden)" in line
