"""A task must be acknowledged before Redis delivers it again (visibility_timeout), or it runs twice."""

import pytest

from achievements_analyser.core.game_enums import Language
from achievements_analyser.crawler.steam_account_client import SteamAccountClient
from achievements_analyser.services.account_sync_service import AccountSyncService
from achievements_analyser.services.game_import_service import GameImportService
from achievements_analyser.task_queue.celery_config import VISIBILITY_TIMEOUT_SECONDS
from achievements_analyser.task_queue.steam_task import SteamTask
from achievements_analyser.task_queue.time_limits import TaskTimeLimits, TimeLimits


@pytest.mark.parametrize(
    "limits",
    [TaskTimeLimits.DEFAULT, TaskTimeLimits.import_game(), TaskTimeLimits.fetch_account()],
    ids=["default", "import_game", "fetch_account"],
)
def test_running_time_and_longest_countdown_stay_below_the_visibility_timeout(limits: TimeLimits) -> None:
    # A message waiting for its countdown is already delivered, i.e. unacknowledged, too
    assert limits.hard_seconds + SteamTask.RETRY_BACKOFF_MAX_SECONDS < VISIBILITY_TIMEOUT_SECONDS


def test_soft_limit_comes_before_the_hard_one() -> None:
    for limits in (TaskTimeLimits.DEFAULT, TaskTimeLimits.import_game(), TaskTimeLimits.fetch_account()):
        assert limits.soft_seconds < limits.hard_seconds


def test_import_game_has_time_for_every_steam_call_of_every_language() -> None:
    calls = GameImportService.API_CALLS_PER_LANGUAGE * len(Language)

    assert TaskTimeLimits.import_game().soft_seconds >= calls * TaskTimeLimits.worst_steam_call_seconds()


def test_import_game_grows_with_the_languages() -> None:
    assert TaskTimeLimits.import_game(10).soft_seconds > TaskTimeLimits.import_game(2).soft_seconds
    assert TaskTimeLimits.import_game(1) == TaskTimeLimits.DEFAULT


def test_fetch_account_has_time_for_every_steam_call() -> None:
    calls = AccountSyncService.FETCH_ACCOUNT_CALLS + SteamAccountClient.PROBE_CALLS

    assert TaskTimeLimits.fetch_account().soft_seconds >= calls * TaskTimeLimits.worst_steam_call_seconds()


def test_a_sync_is_stalled_only_after_the_longest_silence_of_any_task() -> None:
    attempts = SteamTask.MAX_RETRIES + 1

    for limits in (TaskTimeLimits.import_game(), TaskTimeLimits.fetch_account()):
        assert TaskTimeLimits.longest_silence_seconds() >= attempts * limits.soft_seconds
    assert TaskTimeLimits.stalled_after().total_seconds() > TaskTimeLimits.longest_silence_seconds()
