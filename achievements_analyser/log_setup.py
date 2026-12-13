"""Logging of the web app, worker and beat: lines of text on stdout, where Docker collects them."""

import logging
import sys
import time
from typing import Final

# e.g. 2026-12-13T17:50:01.123Z INFO ForkPoolWorker-2 achievements_analyser.account_sync: ...
LOG_FORMAT: Final = "%(asctime)s.%(msecs)03dZ %(levelname)s %(processName)s %(name)s: %(message)s"
DATE_FORMAT: Final = "%Y-%m-%dT%H:%M:%S"
# Marks our handler, so a second call replaces it instead of writing every line twice
HANDLER_NAME: Final = "achievements_analyser"


def configure_logging(level: str) -> None:
    """Send every logger without a handler of its own through the root logger to stdout."""
    formatter = logging.Formatter(LOG_FORMAT, DATE_FORMAT)
    formatter.converter = time.gmtime
    handler = logging.StreamHandler(sys.stdout)
    handler.set_name(HANDLER_NAME)
    handler.setFormatter(formatter)
    root = logging.getLogger()
    for old in [old for old in root.handlers if old.get_name() == HANDLER_NAME]:
        root.removeHandler(old)
    root.addHandler(handler)
    root.setLevel(level)
