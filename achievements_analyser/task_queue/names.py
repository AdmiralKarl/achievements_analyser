"""Queue and task names. Worker, beat and the web app send by these names, without loading the task modules."""

from typing import Final

QUEUE_BACKGROUND: Final = "background"
# Small tasks someone waits for; the main worker takes them too, an optional worker only these
QUEUE_INTERACTIVE: Final = "interactive"

# Every task the worker registers; test_names.py compares it with the worker
ALL_TASKS: Final[frozenset[str]] = frozenset()
INTERACTIVE_TASKS: Final[frozenset[str]] = frozenset()


def task_routes() -> dict[str, dict[str, str]]:
    """Everything else goes to the background queue (task_default_queue)."""
    return {name: {"queue": QUEUE_INTERACTIVE} for name in sorted(INTERACTIVE_TASKS)}
