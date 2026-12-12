"""QueueAdminService with a fake store and a fake queue."""

from typing import Optional

import pytest

from achievements_analyser.queue_admin import (
    AccountKnownError,
    InvalidAccountNameError,
    InvalidProfileError,
    QueueAdminService,
    QueuedSync,
    UnknownAccountError,
)
from achievements_analyser.stores import SyncActiveError
from achievements_analyser.sync_dto import KnownAccount
from tests.fakes import FakeQueueControl, FakeTransactions

STEAM_ID = "76561198000000042"


class FakeQueueAdminStore:
    def __init__(self) -> None:
        self.accounts = {7: KnownAccount(7, "Gorgo")}
        self.external_ids = {7: STEAM_ID}
        self.syncs: list[tuple[str, Optional[int], Optional[str], int]] = []
        self.active: set[str] = set()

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


def _service(queue: Optional[FakeQueueControl] = None) -> tuple[QueueAdminService, FakeQueueAdminStore]:
    store = FakeQueueAdminStore()
    return QueueAdminService(FakeTransactions(store), queue or FakeQueueControl()), store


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
