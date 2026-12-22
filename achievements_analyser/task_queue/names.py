"""Queue and task names. Worker, beat and the web app send by these names, without loading the task modules."""

from typing import Final

QUEUE_BACKGROUND: Final = "background"
# Short tasks someone waits for or that must run on time, with only a few calls to Steam if any;
# the main worker takes them too, an optional worker only these
QUEUE_INTERACTIVE: Final = "interactive"

START_NEXT_SYNC: Final = "sync.start_next_sync"
FETCH_ACCOUNT: Final = "sync.fetch_account"
PLAN_SYNC: Final = "sync.plan_sync"
PLAN_ALL_GAMES: Final = "sync.plan_all_games"
PLAN_PERCENTAGES: Final = "sync.plan_percentages"
CHECK_PERCENTAGES: Final = "sync.check_percentages"
IMPORT_GAME: Final = "sync.import_game"
LINK_GAME: Final = "sync.link_game"
FINISH_SYNC: Final = "sync.finish_sync"
FAIL_SYNC: Final = "sync.fail_sync"
# Sent by the web app, the row in the sync table comes first
IMPORT_SINGLE_GAME: Final = "sync.import_single_game"
# Run by beat
ENQUEUE_DUE_SYNCS: Final = "sync.enqueue_due_syncs"
ENQUEUE_PERCENTAGES: Final = "sync.enqueue_percentages"
ABORT_STALLED_SYNCS: Final = "sync.abort_stalled_syncs"
DELETE_OLD_SYNCS: Final = "sync.delete_old_syncs"

# Every task the worker registers; test_worker.py compares it with the worker
ALL_TASKS: Final[frozenset[str]] = frozenset(
    {
        START_NEXT_SYNC, FETCH_ACCOUNT, PLAN_SYNC, PLAN_ALL_GAMES, PLAN_PERCENTAGES, IMPORT_GAME, LINK_GAME,
        CHECK_PERCENTAGES, FINISH_SYNC, FAIL_SYNC, IMPORT_SINGLE_GAME, ENQUEUE_DUE_SYNCS, ENQUEUE_PERCENTAGES,
        ABORT_STALLED_SYNCS, DELETE_OLD_SYNCS,
    }
)
INTERACTIVE_TASKS: Final[frozenset[str]] = frozenset(
    {IMPORT_SINGLE_GAME, ENQUEUE_DUE_SYNCS, ENQUEUE_PERCENTAGES, ABORT_STALLED_SYNCS, DELETE_OLD_SYNCS}
)


def task_routes() -> dict[str, dict[str, str]]:
    """Everything else goes to the background queue (task_default_queue)."""
    return {name: {"queue": QUEUE_INTERACTIVE} for name in sorted(INTERACTIVE_TASKS)}
