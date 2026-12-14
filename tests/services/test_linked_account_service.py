"""LinkedAccountService with a fake database (no Docker needed)."""

import pytest

from achievements_analyser.api_dto.me_dto import LinkedAccount
from achievements_analyser.core.account_enums import AccountVisibility
from achievements_analyser.core.game_enums import Platform
from achievements_analyser.services.linked_account_service import (
    AccountNotLinkedError,
    LinkedAccountService,
    UnknownAccountError,
)

USER, OTHER_USER = 1, 2
KNOWN_ACCOUNTS = frozenset({10, 11, 12})


class FakeStore:
    """Keeps the links as (web user, account) → is_main, in insertion order like linked_at."""

    def __init__(self) -> None:
        self.links: dict[tuple[int, int], bool] = {}

    def account_exists(self, account_id: int) -> bool:
        return account_id in KNOWN_ACCOUNTS

    def linked_accounts(self, web_user_id: int) -> list[LinkedAccount]:
        return [
            LinkedAccount(account_id, Platform.STEAM, str(account_id), f"name {account_id}", "display", None, is_main, AccountVisibility.PUBLIC)
            for (user, account_id), is_main in self.links.items()
            if user == web_user_id
        ]

    def add_link(self, web_user_id: int, account_id: int, is_main: bool) -> bool:
        if (web_user_id, account_id) in self.links:
            return False
        self.links[web_user_id, account_id] = is_main
        return True

    def remove_link(self, web_user_id: int, account_id: int) -> bool:
        return self.links.pop((web_user_id, account_id), None) is not None

    def set_main(self, web_user_id: int, account_id: int, is_main: bool) -> bool:
        if (web_user_id, account_id) not in self.links:
            return False
        for key in self.links:
            if key[0] == web_user_id and is_main:
                self.links[key] = False
        self.links[web_user_id, account_id] = is_main
        return True


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
def service(store: FakeStore) -> LinkedAccountService:
    return LinkedAccountService(store)


def _main_ids(service: LinkedAccountService, web_user_id: int = USER) -> list[int]:
    return [account.account_id for account in service.linked_accounts(web_user_id) if account.is_main]


def test_the_first_linked_account_becomes_the_main_account(service: LinkedAccountService) -> None:
    assert service.link(USER, 10) is True
    assert service.link(USER, 11) is True

    assert [account.account_id for account in service.linked_accounts(USER)] == [10, 11]
    assert _main_ids(service) == [10]


def test_linking_twice_changes_nothing(service: LinkedAccountService) -> None:
    service.link(USER, 10)
    service.set_main(USER, 10, False)

    assert service.link(USER, 10) is False
    assert _main_ids(service) == []


def test_an_unknown_account_cannot_be_linked(service: LinkedAccountService, store: FakeStore) -> None:
    with pytest.raises(UnknownAccountError):
        service.link(USER, 99)

    assert store.links == {}


def test_several_users_may_link_the_same_account(service: LinkedAccountService) -> None:
    service.link(USER, 10)
    service.link(OTHER_USER, 10)

    assert _main_ids(service, USER) == [10]
    assert _main_ids(service, OTHER_USER) == [10]


def test_unlinking_the_main_account_promotes_no_other(service: LinkedAccountService) -> None:
    service.link(USER, 10)
    service.link(USER, 11)

    service.unlink(USER, 10)

    assert [account.account_id for account in service.linked_accounts(USER)] == [11]
    assert _main_ids(service) == []


def test_after_unlinking_everything_the_next_link_is_main_again(service: LinkedAccountService) -> None:
    service.link(USER, 10)
    service.unlink(USER, 10)

    service.link(USER, 11)

    assert _main_ids(service) == [11]


def test_set_main_moves_the_main_account(service: LinkedAccountService) -> None:
    service.link(USER, 10)
    service.link(USER, 11)

    service.set_main(USER, 11, True)
    assert _main_ids(service) == [11]

    service.set_main(USER, 11, False)
    assert _main_ids(service) == []


def test_set_main_does_not_touch_other_users(service: LinkedAccountService) -> None:
    service.link(USER, 10)
    service.link(OTHER_USER, 10)
    service.link(OTHER_USER, 11)

    service.set_main(OTHER_USER, 11, True)

    assert _main_ids(service, USER) == [10]


@pytest.mark.parametrize("account_id", [10, 99])
def test_unlinked_accounts_cannot_be_changed(service: LinkedAccountService, account_id: int) -> None:
    service.link(OTHER_USER, 10)

    with pytest.raises(AccountNotLinkedError):
        service.unlink(USER, account_id)
    with pytest.raises(AccountNotLinkedError):
        service.set_main(USER, account_id, True)
