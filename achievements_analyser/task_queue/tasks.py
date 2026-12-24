"""The tasks of the worker, registered on a given app with their dependencies. There is no module-level app.

An account sync runs as one workflow; the sync table (services/sync_queue_service.py) says which sync is next:

    start_next_sync
      └─ fetch_account [1] | plan_sync [2]                  link_error: fail_sync
           └─ replaced by chord(one entry per game, finish_sync [7])
                entry: import_game [5] | link_game [6], or only one of them

The import of all games is a workflow in the same queue: plan_all_games is replaced by a chord of import_game [5]
and finish_sync [7]. The percentages are fetched the same way, by plan_percentages and check_percentages.

A single game imported by hand is one task, import_single_game, in the interactive queue.

DTOs cross the task boundaries as JSON (msgspec.to_builtins, msgspec.convert).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Concatenate, Final, Optional

import msgspec
from celery import Celery, chain, chord
from celery.canvas import Signature
from celery.utils import uuid

from achievements_analyser.core.sync_dto import PlannedWork, StartedSync
from achievements_analyser.core.sync_enums import SyncKind
from achievements_analyser.services.account_sync_service import (
    AccountSyncPlan,
    AccountSyncService,
    FetchedAccount,
    GameLink,
    LinkResult,
)
from achievements_analyser.services.game_import_service import GameImportService, ImportResult
from achievements_analyser.services.sync_queue_service import SyncQueueService
from achievements_analyser.task_queue import names
from achievements_analyser.task_queue.steam_task import SteamTask
from achievements_analyser.task_queue.time_limits import TaskTimeLimits, TimeLimits

# Result of a game task that gave up; link_game stops after it, like after a skipped import
FAILED: Final = "failed"
# Result of a task whose sync has ended (failed, aborted): it does nothing, so the queue empties quickly
SYNC_ENDED: Final = "sync_ended"


@dataclass(frozen=True)
class WorkerDeps:
    """Built once by the worker's composition root, passed to every task."""

    game_import: GameImportService
    account_sync: AccountSyncService
    sync_queue: SyncQueueService


@dataclass(frozen=True, slots=True)
class GameWork:
    """The tasks of one game in a sync: an import, a link, or an import followed by a link."""

    app_id: int
    imports: bool
    link: Optional[GameLink]


def game_work(plan: AccountSyncPlan) -> list[GameWork]:
    """One entry per game; games to import or update that are also to link get both in one chain."""
    links = {link.app_id: link for link in plan.games_to_link}
    work = [GameWork(app_id, True, links.pop(app_id, None)) for app_id in sorted({*plan.games_to_import, *plan.games_to_update})]
    work += [GameWork(link.app_id, False, link) for link in links.values()]
    return work


def planned_work(work: list[GameWork]) -> PlannedWork:
    return PlannedWork(
        games=len(work), imports=sum(game.imports for game in work), links=sum(game.link is not None for game in work)
    )


def task(
    app: Celery, name: str, limits: TimeLimits = TaskTimeLimits.DEFAULT
) -> Callable[[Callable[Concatenate[SteamTask, ...], Any]], SteamTask]:
    """The only way to register a task: shared=False, so the task stays with this app.

    A shared task (Celery's default) would also join every app built later in the process, and with the same
    name Celery keeps the first function, i.e. the dependencies of another app.
    """
    return app.task(
        name=name,
        shared=False,
        bind=True,
        base=SteamTask,
        soft_time_limit=limits.soft_seconds,
        time_limit=limits.hard_seconds,
    )


def _describe(error: object) -> str:
    if isinstance(error, BaseException):
        return f"{type(error).__name__}: {error}"
    # The result expired or was never stored
    return "unknown error"


def register_tasks(app: Celery, deps: WorkerDeps) -> None:
    sync_queue = deps.sync_queue

    @task(app, names.START_NEXT_SYNC)
    def start_next_sync(self: SteamTask) -> Optional[int]:
        """Start the next waiting sync, if none runs. Sent whenever a sync ends."""
        # Every task of the workflow gets it as root_id
        workflow_id = uuid()
        started = sync_queue.start_next(workflow_id)
        if started is None:
            return None
        # Stays linked when the planning task replaces itself, then to every task of the chord too
        _workflow(started, workflow_id).apply_async(link_error=fail_sync.si(started.sync_id))
        return started.sync_id

    def _workflow(started: StartedSync, workflow_id: str) -> Signature[Any]:
        match started.kind:
            case SyncKind.ALL_GAMES:
                return plan_all_games.si(started.sync_id).set(task_id=workflow_id)
            case SyncKind.PERCENTAGES:
                return plan_percentages.si(started.sync_id).set(task_id=workflow_id)
            case SyncKind.ACCOUNT if started.external_id is not None:
                return chain(
                    fetch_account.si(started.sync_id, started.external_id).set(task_id=workflow_id),
                    plan_sync.s(started.sync_id, started.new_account_name),
                )
            case _:
                raise ValueError(f"No workflow for {started}")

    @task(app, names.FETCH_ACCOUNT, TaskTimeLimits.fetch_account())
    def fetch_account(self: SteamTask, sync_id: int, external_id: str) -> Optional[dict[str, Any]]:
        """[1] Only Steam. After the last attempt the error reaches fail_sync. None if the sync has ended."""
        if not sync_queue.is_running(sync_id):
            return None
        try:
            fetched = deps.account_sync.fetch_account(external_id)
        except self.TRANSIENT_ERRORS as error:
            self.retry_or_raise(error)
        sync_queue.note_progress(sync_id)
        return msgspec.to_builtins(fetched)

    @task(app, names.PLAN_SYNC)
    def plan_sync(
        self: SteamTask, fetched: Optional[dict[str, Any]], sync_id: int, new_account_name: Optional[str]
    ) -> Any:
        """[2] Only the database. Replaces itself with a chord of the game tasks; an empty one finishes at once."""
        if fetched is None or not sync_queue.is_running(sync_id):
            return None
        plan = deps.account_sync.plan_sync(msgspec.convert(fetched, FetchedAccount), new_account_name)
        work = game_work(plan)
        sync_queue.record_plan(sync_id, plan.account_id, planned_work(work))
        header = [_game_tasks(sync_id, plan, game) for game in work]
        return self.replace(chord(header, finish_sync.si(sync_id)))

    @task(app, names.PLAN_ALL_GAMES)
    def plan_all_games(self: SteamTask, sync_id: int) -> Any:
        """Only the database. Replaces itself with a chord like plan_sync, one full import per stored game."""
        if not sync_queue.is_running(sync_id):
            return None
        header = [import_game.si(sync_id, app_id, True, full=True) for app_id in sync_queue.plan_all_games(sync_id)]
        return self.replace(chord(header, finish_sync.si(sync_id)))

    @task(app, names.PLAN_PERCENTAGES)
    def plan_percentages(self: SteamTask, sync_id: int) -> Any:
        """Only the database. Replaces itself with a chord like plan_all_games, one check per game that is due."""
        if not sync_queue.is_running(sync_id):
            return None
        header = [check_percentages.si(sync_id, app_id) for app_id in sync_queue.plan_percentages(sync_id)]
        return self.replace(chord(header, finish_sync.si(sync_id)))

    def _game_tasks(sync_id: int, plan: AccountSyncPlan, game: GameWork) -> Signature[Any]:
        if game.link is None:
            return import_game.si(sync_id, game.app_id, True)
        link = msgspec.to_builtins(game.link)
        if not game.imports:
            return link_game.si(None, sync_id, plan.account_id, plan.external_id, link, True)
        return import_game.si(sync_id, game.app_id, False) | link_game.s(sync_id, plan.account_id, plan.external_id, link, True)

    @task(app, names.IMPORT_GAME, TaskTimeLimits.import_game())
    def import_game(self: SteamTask, sync_id: int, app_id: int, ends_game: bool, full: bool = False) -> str:
        """[5] Returns the ImportResult, FAILED or SYNC_ENDED, for a link_game after it."""
        if not sync_queue.is_running(sync_id):
            return SYNC_ENDED
        try:
            result = deps.game_import.import_game(app_id, full=full)
        except self.GAME_ERRORS as error:
            sync_queue.record_import_failure(sync_id, app_id, self.failure_reason(error), ends_game)
            return FAILED
        sync_queue.record_import(sync_id, app_id, result, ends_game)
        return result.value

    @task(app, names.CHECK_PERCENTAGES)
    def check_percentages(self: SteamTask, sync_id: int, app_id: int) -> Any:
        """Counts like an import. A game whose schema has changed is imported instead."""
        if not sync_queue.is_running(sync_id):
            return SYNC_ENDED
        try:
            updated = deps.game_import.check_percentages(app_id)
        except self.GAME_ERRORS as error:
            sync_queue.record_import_failure(sync_id, app_id, self.failure_reason(error), ends_game=True)
            return FAILED
        if not updated:
            sync_queue.note_progress(sync_id)
            return self.replace(import_game.si(sync_id, app_id, True))
        sync_queue.record_import(sync_id, app_id, ImportResult.UPDATED, ends_game=True)
        return ImportResult.UPDATED.value

    @task(app, names.LINK_GAME)
    def link_game(
        self: SteamTask,
        previous: Optional[str],
        sync_id: int,
        account_id: int,
        external_id: str,
        link: dict[str, Any],
        may_reimport: bool,
    ) -> Any:
        """[6] `previous`: the result of the import_game before it, None without one."""
        game_link = msgspec.convert(link, GameLink)
        app_id = game_link.app_id
        if not sync_queue.is_running(sync_id):
            return SYNC_ENDED
        if previous in (ImportResult.SKIPPED.value, FAILED):
            sync_queue.record_link_dropped(sync_id, app_id)
            return previous
        try:
            result = deps.account_sync.link_game(account_id, external_id, game_link)
        except self.GAME_ERRORS as error:
            sync_queue.record_link_failure(sync_id, app_id, self.failure_reason(error))
            return FAILED
        if result is LinkResult.SCHEMA_OUTDATED and may_reimport:
            # Only once: if the new import does not help, the game counts as failed
            sync_queue.record_reimport(sync_id)
            return self.replace(
                import_game.si(sync_id, app_id, False) | link_game.s(sync_id, account_id, external_id, link, False)
            )
        sync_queue.record_link(sync_id, app_id, result)
        return result.value

    @task(app, names.FINISH_SYNC)
    def finish_sync(self: SteamTask, sync_id: int) -> None:
        """[7] Runs once every game task has ended; the counters are in the sync table already.

        Runs for a sync that has ended too, once its last tasks are through; then it changes nothing.
        """
        if sync_queue.finish(sync_id):
            start_next_sync.delay()

    @task(app, names.FAIL_SYNC)
    def fail_sync(self: SteamTask, sync_id: int) -> None:
        """link_error of the workflow: a step raised after its last attempt, or a task hit its hard time limit.

        Comes once per failed task of the chord; only the first one ends the sync and starts the next.
        Game tasks running at that moment still add to its counters, the others stop without counting.
        """
        # Celery sends an errback with the failed task as parent. Not as argument: the chord links an immutable copy.
        failed_task_id = self.request.parent_id
        error = None if failed_task_id is None else self.AsyncResult(failed_task_id).result
        if sync_queue.fail(sync_id, _describe(error)):
            start_next_sync.delay()

    @task(app, names.IMPORT_SINGLE_GAME, TaskTimeLimits.import_game())
    def import_single_game(self: SteamTask, sync_id: int) -> Optional[str]:
        """Import one game by hand (admin page). Sent with link_error=fail_sync(sync_id), like an account sync.

        Returns the ImportResult or FAILED; None if the row was started or ended by another task.
        """
        task_id = self.request.id
        if task_id is None:
            # Celery gives every task it runs an id
            raise RuntimeError("import_single_game runs only as a task")
        app_id = sync_queue.start_game(sync_id, task_id)
        if app_id is None:
            return None
        try:
            result = deps.game_import.import_game(app_id, full=True)
        except self.GAME_ERRORS as error:
            sync_queue.record_import_failure(sync_id, app_id, self.failure_reason(error), ends_game=True)
            sync_queue.finish(sync_id)
            return FAILED
        sync_queue.record_import(sync_id, app_id, result, ends_game=True)
        sync_queue.finish(sync_id)
        return result.value

    @task(app, names.ENQUEUE_DUE_SYNCS)
    def enqueue_due_syncs(self: SteamTask) -> int:
        """Beat, every hour. Starts the queue in any case, in case a start got lost (e.g. a worker restarted)."""
        queued = sync_queue.enqueue_due()
        start_next_sync.delay()
        return queued

    @task(app, names.ENQUEUE_PERCENTAGES)
    def enqueue_percentages(self: SteamTask) -> bool:
        """Beat, every percentage_sync.interval_minutes."""
        queued = sync_queue.enqueue_percentages()
        if queued:
            start_next_sync.delay()
        return queued

    @task(app, names.ABORT_STALLED_SYNCS)
    def abort_stalled_syncs(self: SteamTask) -> int:
        """Beat, every few minutes. Starts the queue in any case, like enqueue_due_syncs."""
        aborted = sync_queue.abort_stalled()
        start_next_sync.delay()
        return aborted

    @task(app, names.DELETE_OLD_SYNCS)
    def delete_old_syncs(self: SteamTask) -> int:
        """Beat, once a day."""
        return sync_queue.delete_old()
