"""LinkedAccountRepository and the web_user_linked_account table against a PostgreSQL test container (see conftest.py)."""

from typing import Optional

import pytest
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.me_dto import LinkedAccount
from achievements_analyser.core.account_enums import AccountVisibility
from achievements_analyser.core.game_enums import Platform
from achievements_analyser.database.models.game_models import PlayerAccount
from achievements_analyser.database.models.user_models import WebUser, WebUserLinkedAccount
from achievements_analyser.database.repositories.linked_account_repository import LinkedAccountRepository

pytestmark = pytest.mark.db


def _add_user(session: Session, username: str) -> int:
    user = WebUser(username=username, password="argon2-hash", active=True, fs_uniquifier=f"u-{username}")
    session.add(user)
    session.flush()
    return user.id


def _add_account(session: Session, name: str, external_id: str, game_details_public: Optional[bool] = None) -> int:
    account = PlayerAccount(
        platform=Platform.STEAM,
        external_id=external_id,
        name=name,
        display_name=f"{name} on Steam",
        is_public=True,
        game_details_public=game_details_public,
    )
    session.add(account)
    session.flush()
    return account.id


def _main_ids(repository: LinkedAccountRepository, web_user_id: int) -> list[int]:
    return [account.account_id for account in repository.linked_accounts(web_user_id) if account.is_main]


def test_links_are_read_with_the_account_data(session: Session) -> None:
    user = _add_user(session, "alice")
    first = _add_account(session, "Alice", "76561198000000001", game_details_public=True)
    second = _add_account(session, "Smurf", "76561198000000002")
    repository = LinkedAccountRepository(session)

    assert repository.add_link(user, first, is_main=True) is True
    assert repository.add_link(user, second, is_main=False) is True

    assert repository.linked_accounts(user) == [
        LinkedAccount(first, Platform.STEAM, "76561198000000001", "Alice", "Alice on Steam", None, is_main=True, visibility=AccountVisibility.PUBLIC),
        LinkedAccount(second, Platform.STEAM, "76561198000000002", "Smurf", "Smurf on Steam", None, is_main=False, visibility=AccountVisibility.UNKNOWN),
    ]


def test_add_link_twice_keeps_the_first_link(session: Session) -> None:
    user = _add_user(session, "alice")
    account = _add_account(session, "Alice", "76561198000000001")
    repository = LinkedAccountRepository(session)
    repository.add_link(user, account, is_main=True)

    assert repository.add_link(user, account, is_main=False) is False
    assert _main_ids(repository, user) == [account]


def test_each_user_has_at_most_one_main_account(session: Session) -> None:
    user = _add_user(session, "alice")
    first = _add_account(session, "Alice", "76561198000000001")
    second = _add_account(session, "Smurf", "76561198000000002")
    repository = LinkedAccountRepository(session)
    repository.add_link(user, first, is_main=True)

    with pytest.raises(IntegrityError), session.begin_nested():
        repository.add_link(user, second, is_main=True)


def test_several_users_may_have_the_same_main_account(session: Session) -> None:
    alice, carol = _add_user(session, "alice"), _add_user(session, "carol")
    account = _add_account(session, "Alice", "76561198000000001")
    repository = LinkedAccountRepository(session)

    repository.add_link(alice, account, is_main=True)
    repository.add_link(carol, account, is_main=True)

    assert _main_ids(repository, alice) == _main_ids(repository, carol) == [account]


def test_set_main_moves_the_main_account(session: Session) -> None:
    user, other = _add_user(session, "alice"), _add_user(session, "carol")
    first = _add_account(session, "Alice", "76561198000000001")
    second = _add_account(session, "Smurf", "76561198000000002")
    repository = LinkedAccountRepository(session)
    repository.add_link(user, first, is_main=True)
    repository.add_link(user, second, is_main=False)
    repository.add_link(other, first, is_main=True)

    assert repository.set_main(user, second, True) is True
    assert _main_ids(repository, user) == [second]
    # Setting it again is no conflict with itself
    assert repository.set_main(user, second, True) is True

    assert repository.set_main(user, second, False) is True
    assert _main_ids(repository, user) == []
    assert _main_ids(repository, other) == [first]


def test_set_main_and_remove_link_need_a_link(session: Session) -> None:
    user = _add_user(session, "alice")
    account = _add_account(session, "Alice", "76561198000000001")
    repository = LinkedAccountRepository(session)

    assert repository.set_main(user, account, True) is False
    assert repository.remove_link(user, account) is False

    repository.add_link(user, account, is_main=True)
    assert repository.remove_link(user, account) is True
    assert repository.linked_accounts(user) == []


def test_account_exists(session: Session) -> None:
    account = _add_account(session, "Alice", "76561198000000001")
    repository = LinkedAccountRepository(session)

    assert repository.account_exists(account) is True
    assert repository.account_exists(account + 1) is False


def test_deleting_an_account_or_a_user_removes_the_links(session: Session) -> None:
    alice, carol = _add_user(session, "alice"), _add_user(session, "carol")
    kept = _add_account(session, "Alice", "76561198000000001")
    deleted = _add_account(session, "Smurf", "76561198000000002")
    repository = LinkedAccountRepository(session)
    for user in (alice, carol):
        repository.add_link(user, kept, is_main=True)
        repository.add_link(user, deleted, is_main=False)

    session.execute(delete(PlayerAccount).where(PlayerAccount.id == deleted))
    session.execute(delete(WebUser).where(WebUser.id == carol))

    links = session.execute(select(WebUserLinkedAccount.web_user_id, WebUserLinkedAccount.account_id)).all()
    assert [tuple(link) for link in links] == [(alice, kept)]


def test_is_main_defaults_to_false_in_the_database(session: Session) -> None:
    user = _add_user(session, "alice")
    account = _add_account(session, "Alice", "76561198000000001")
    session.execute(insert(WebUserLinkedAccount).values(web_user_id=user, account_id=account))

    assert LinkedAccountRepository(session).linked_accounts(user)[0].is_main is False
    # linked_at is set by the database
    assert session.scalar(select(WebUserLinkedAccount.linked_at)) is not None
