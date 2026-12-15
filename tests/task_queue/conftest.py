"""Fixtures of the task queue tests."""

import logging
from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def keep_root_logging() -> Iterator[None]:
    """start_worker sets the root logger to ERROR and removes its handlers, for every later test of the run."""
    root = logging.getLogger()
    level, handlers = root.level, list(root.handlers)
    yield
    root.setLevel(level)
    root.handlers[:] = handlers
