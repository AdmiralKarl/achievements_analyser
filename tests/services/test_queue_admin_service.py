"""QueueAdminService with a fake store and a fake queue."""

from typing import Optional

import pytest

from achievements_analyser.core.queue_control import QueueUnreachableError
from achievements_analyser.core.stores import SyncActiveError
from achievements_analyser.core.sync_dto import KnownAccount, SyncTarget
from achievements_analyser.core.sync_enums import SyncKind, SyncStatus, SyncTrigger
from achievements_analyser.services.queue_admin_service import (
    AccountKnownError,
    ImportEffort,
    InvalidAccountNameError,
    InvalidProfileError,
    QueueAdminService,
    QueuedSync,
    SyncEndedError,
    UnknownAccountError,
    UnknownAppError,
    UnknownSyncError,
)
from tests.fakes import FakeQueueControl, FakeTransactions

STEAM_ID = "76561198000000042"


class FakeQueueAdminStore:
    def __init__(self) -> None:
        self.accounts = {7: KnownAccount(7, "Gorgo")}
        self.external_ids = {7: STEAM_ID}
        self.syncs: list[tuple[str, Optional[int], Optional[str], int]] = []
        self.active: set[str] = set()
        self.targets: dict[int, SyncTarget] = {}
        self.cancelled: list[int] = []
        self.apps = {440}
        self.game_syncs: list[tuple[int, int]] = []
        self.failed: dict[int, str] = {}
        self.all_games_syncs: list[int] = []
        self.percentages_syncs: list[tuple[SyncTrigger, Optional[int]]] = []

    def find_account(self, external_id: str) -> Optional[KnownAccount]:
        return next((self.accounts[id_] for id_, known in self.external_ids.items() if known == external_id), None)

    def account_external_id(self, account_id: int) -> Optional[str]:
        return self.external_ids.get(account_id)

    def add_account_sync(
        self, external_id: str, account_id: Optional[int], new_account_name: Optional[str], requested_by: int
    ) -> int:
        if external_id in self.active:
            raise SyncActiveError(external_id)
        self.active.add(external_id)
        self.syncs.append((external_id, account_id, new_account_name, requested_by))
        return len(self.syncs)

    def delete_account(self, account_id: int) -> bool:
        external_id = self.external_ids.get(account_id)
        if external_id is None:
            return False
        if external_id in self.active:
            raise SyncActiveError(external_id)
        del self.external_ids[account_id], self.accounts[account_id]
        return True

    def sync_target(self, sync_id: int) -> Optional[SyncTarget]:
        return self.targets.get(sync_id)

    def cancel(self, sync_id: int) -> bool:
        if self.targets[sync_id].status.has_ended:
            return False
        self.cancelled.append(sync_id)
        return True

    def knows_app(self, app_id: int) -> bool:
        return app_id in self.apps

    def delete_unowned_games(self) -> int:
        return 3

    def add_game_sync(self, app_id: int, requested_by: int) -> int:
        if any(app == app_id for app, _ in self.game_syncs):
            raise SyncActiveError(str(app_id))
        self.game_syncs.append((app_id, requested_by))
        return 100 + len(self.game_syncs)

    def add_all_games_sync(self, requested_by: int) -> int:
        if self.all_games_syncs:
            raise SyncActiveError("all games")
        self.all_games_syncs.append(requested_by)
        return 200

    def add_percentages_sync(self, trigger: SyncTrigger, requested_by: Optional[int]) -> int:
        self.percentages_syncs.append((trigger, requested_by))
        return 300

    def count_games(self) -> int:
        return 2_000

    def fail_waiting(self, sync_id: int, error: str) -> None:
        self.failed[sync_id] = error


def _service(queue: Optional[FakeQueueControl] = None) -> tuple[QueueAdminService, FakeQueueAdminStore]:
    store = FakeQueueAdminStore()
    return QueueAdminService(FakeTransactions(store), queue or FakeQueueControl(), calls_per_second=3), store


@pytest.mark.parametrize(
    ("profile", "ref"),
    [
        ("76561198000000001", "76561198000000001"),
        (" https://steamcommunity.com/profiles/76561198000000001/ ", "76561198000000001"),
        ("steamcommunity.com/profiles/76561198000000001", "76561198000000001"),
        ("https://steamcommunity.com/id/gorgo", "https://steamcommunity.com/id/gorgo"),
        ("http://www.steamcommunity.com/id/Go_r-go/", "https://steamcommunity.com/id/Go_r-go"),
    ],
)
def test_profile_ref_accepts_ids_and_profile_links(profile: str, ref: str) -> None:
    assert QueueAdminService.profile_ref(profile) == ref


@pytest.mark.parametrize(
    "profile",
    ["", "1234", "86561198000000001", "765611980000000012", "https://example.com/id/gorgo", "https://steamcommunity.com/id/a b"],
)
def test_profile_ref_refuses_everything_else(profile: str) -> None:
    with pytest.raises(InvalidProfileError):
        QueueAdminService.profile_ref(profile)


def test_account_name_drops_spaces_around_it() -> None:
    assert QueueAdminService.account_name("  Klaus der Große  ") == "Klaus der Große"
    assert QueueAdminService.account_name("x" * 64) == "x" * 64


@pytest.mark.parametrize("name", ["", "   ", "x" * 65, "Kla\0us", "Kla\nus", "Kla\x7fus", "Kla\x85us"])
def test_account_name_refuses_empty_long_and_control_characters(name: str) -> None:
    with pytest.raises(InvalidAccountNameError):
        QueueAdminService.account_name(name)


def test_add_account_queues_the_first_sync_and_starts_the_queue() -> None:
    queue = FakeQueueControl()
    service, store = _service(queue)

    assert service.add_account(3, "76561198000000001", " Klaus ") == QueuedSync(1, sent=True)
    assert store.syncs == [("76561198000000001", None, "Klaus", 3)]
    assert queue.starts == 1


def test_add_account_refuses_a_known_account_by_its_id() -> None:
    service, store = _service()

    with pytest.raises(AccountKnownError) as caught:
        service.add_account(3, f"https://steamcommunity.com/profiles/{STEAM_ID}", "Klaus")

    assert caught.value.account == KnownAccount(7, "Gorgo")
    assert store.syncs == []


def test_add_account_checks_before_it_writes() -> None:
    service, store = _service()

    with pytest.raises(InvalidAccountNameError):
        service.add_account(3, "76561198000000001", "")
    assert store.syncs == []


def test_without_the_queue_the_sync_still_waits() -> None:
    service, store = _service(FakeQueueControl(unreachable=True))

    assert service.sync_account(3, 7) == QueuedSync(1, sent=False)
    assert store.syncs == [(STEAM_ID, 7, None, 3)]


def test_sync_account_of_an_unknown_account() -> None:
    service, _ = _service()

    with pytest.raises(UnknownAccountError):
        service.sync_account(3, 99)


def test_a_second_sync_of_the_same_account_is_refused() -> None:
    queue = FakeQueueControl()
    service, _ = _service(queue)
    service.sync_account(3, 7)

    with pytest.raises(SyncActiveError):
        service.sync_account(3, 7)
    assert queue.starts == 1


def _target(
    kind: SyncKind,
    status: SyncStatus,
    external_id: Optional[str] = None,
    account_id: Optional[int] = None,
    new_account_name: Optional[str] = None,
    app_id: Optional[int] = None,
) -> SyncTarget:
    return SyncTarget(kind, status, external_id, account_id, new_account_name, app_id)


@pytest.mark.parametrize(
    "target",
    [
        _target(SyncKind.ACCOUNT, SyncStatus.RUNNING, external_id=STEAM_ID, account_id=7),
        _target(SyncKind.ALL_GAMES, SyncStatus.RUNNING),
    ],
    ids=["account", "all games"],
)
def test_cancelling_a_queued_sync_starts_the_next_one(target: SyncTarget) -> None:
    queue = FakeQueueControl()
    service, store = _service(queue)
    store.targets[5] = target

    service.cancel(5)

    assert (store.cancelled, queue.starts) == ([5], 1)


def test_cancelling_a_game_sync_leaves_the_queue_alone() -> None:
    queue = FakeQueueControl()
    service, store = _service(queue)
    store.targets[5] = _target(SyncKind.GAME, SyncStatus.WAITING, app_id=440)

    service.cancel(5)

    assert (store.cancelled, queue.starts) == ([5], 0)


def test_cancel_refuses_unknown_and_ended_syncs() -> None:
    service, store = _service()
    store.targets[5] = _target(SyncKind.ACCOUNT, SyncStatus.FINISHED, external_id=STEAM_ID)

    with pytest.raises(UnknownSyncError):
        service.cancel(6)
    with pytest.raises(SyncEndedError):
        service.cancel(5)


def test_retry_of_a_new_account_that_was_saved_meanwhile_keeps_its_name() -> None:
    service, store = _service()
    store.targets[5] = _target(SyncKind.ACCOUNT, SyncStatus.FAILED, external_id=STEAM_ID, new_account_name="Klaus")

    assert service.retry(3, 5) == QueuedSync(1, sent=True)
    assert store.syncs == [(STEAM_ID, 7, None, 3)]


def test_retry_of_a_new_account_names_it_again() -> None:
    service, store = _service()
    store.targets[5] = _target(
        SyncKind.ACCOUNT, SyncStatus.ABORTED, external_id="https://steamcommunity.com/id/klaus", new_account_name="Klaus"
    )

    service.retry(3, 5)

    assert store.syncs == [("https://steamcommunity.com/id/klaus", None, "Klaus", 3)]


def test_retry_refuses_a_known_account_that_was_deleted_since() -> None:
    service, store = _service()
    store.targets[5] = _target(SyncKind.ACCOUNT, SyncStatus.FINISHED, external_id="76561198000000001")

    with pytest.raises(UnknownAccountError):
        service.retry(3, 5)
    assert store.syncs == []


def test_delete_account() -> None:
    service, store = _service()

    service.delete_account(7)

    assert store.find_account(STEAM_ID) is None
    with pytest.raises(UnknownAccountError):
        service.delete_account(7)


def test_delete_account_refuses_while_a_sync_of_it_waits_or_runs() -> None:
    service, store = _service()
    store.active.add(STEAM_ID)

    with pytest.raises(SyncActiveError):
        service.delete_account(7)
    assert store.find_account(STEAM_ID) is not None


def test_retry_of_a_game_imports_it_again() -> None:
    queue = FakeQueueControl()
    service, store = _service(queue)
    store.targets[5] = _target(SyncKind.GAME, SyncStatus.CANCELLED, app_id=440)

    assert service.retry(3, 5) == QueuedSync(101, sent=True)
    assert queue.games == [101]


def test_retry_refuses_a_sync_that_did_not_end() -> None:
    service, store = _service()
    store.targets[5] = _target(SyncKind.ACCOUNT, SyncStatus.WAITING, external_id=STEAM_ID)

    with pytest.raises(SyncActiveError):
        service.retry(3, 5)


def test_import_all_games_waits_once_and_starts_the_queue() -> None:
    queue = FakeQueueControl()
    service, store = _service(queue)

    assert service.import_all_games(3) == QueuedSync(200, sent=True)
    with pytest.raises(SyncActiveError):
        service.import_all_games(4)
    assert (store.all_games_syncs, queue.starts) == ([3], 1)


def test_retry_of_all_games_queues_them_again() -> None:
    queue = FakeQueueControl()
    service, store = _service(queue)
    store.targets[5] = _target(SyncKind.ALL_GAMES, SyncStatus.FAILED)

    assert service.retry(3, 5) == QueuedSync(200, sent=True)
    assert (store.all_games_syncs, queue.starts, queue.games) == ([3], 1, [])


def test_retry_of_the_percentages_queues_a_manual_run() -> None:
    queue = FakeQueueControl()
    service, store = _service(queue)
    store.targets[5] = _target(SyncKind.PERCENTAGES, SyncStatus.CANCELLED)

    assert service.retry(3, 5) == QueuedSync(300, sent=True)
    assert (store.percentages_syncs, queue.starts) == ([(SyncTrigger.MANUAL, 3)], 1)


def test_all_games_effort_rounds_the_seconds_up() -> None:
    service, _ = _service()

    # 2,000 games, 2 calls in each of 2 languages, 3 calls per second
    assert service.all_games_effort() == ImportEffort(games=2_000, seconds=2_667)


def test_import_game_of_an_unknown_app() -> None:
    service, _ = _service()

    with pytest.raises(UnknownAppError):
        service.import_game(3, 999)


def test_import_game_without_the_queue_fails_the_sync() -> None:
    service, store = _service(FakeQueueControl(unreachable=True))

    with pytest.raises(QueueUnreachableError):
        service.import_game(3, 440)

    assert store.failed == {101: "the task queue was not reachable"}
