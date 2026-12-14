"""The tables of the groups against a real PostgreSQL test container (see conftest.py). Needs Docker."""

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.database.models.account_models import PlayerAccount
from achievements_analyser.database.models.group_models import AccountGroup, AccountGroupMember
from achievements_analyser.database.models.user_models import WebUser

pytestmark = pytest.mark.db


def _add_user(session: Session, name: str = "alice") -> int:
    user = WebUser(username=name, password="hash", active=True, fs_uniquifier=name)
    session.add(user)
    session.flush()
    return user.id


def _add_group(session: Session, created_by: int, name: str, *members: str) -> int:
    """A group of new accounts with these names."""
    accounts = [
        PlayerAccount(platform=Platform.STEAM, external_id=member, name=member, display_name=member, is_public=True) for member in members
    ]
    group = AccountGroup(name=name, created_by=created_by)
    session.add_all([group, *accounts])
    session.flush()
    session.add_all(AccountGroupMember(group_id=group.id, account_id=account.id) for account in accounts)
    session.flush()
    return group.id


def test_group_names_are_unique_regardless_of_case(session: Session) -> None:
    user = _add_user(session)
    _add_group(session, user, "Koop-Runde")

    with pytest.raises(IntegrityError, match="ix_account_group_name_lower"):
        _add_group(session, user, "koop-runde")


# Plain SQL in the tests below, so the database's ON DELETE CASCADE does the work


def test_deleting_a_user_deletes_their_groups_but_no_account(session: Session) -> None:
    alice, bob = _add_user(session, "alice"), _add_user(session, "bob")
    _add_group(session, alice, "of alice", "A", "B")
    of_bob = _add_group(session, bob, "of bob", "C", "D")

    session.execute(delete(WebUser).where(WebUser.id == alice))

    assert session.scalars(select(AccountGroup.id)).all() == [of_bob]
    assert session.scalars(select(AccountGroupMember.group_id).distinct()).all() == [of_bob]
    assert session.scalars(select(PlayerAccount.name).order_by(PlayerAccount.name)).all() == ["A", "B", "C", "D"]


def test_a_deleted_account_leaves_its_groups(session: Session) -> None:
    group = _add_group(session, _add_user(session), "group", "A", "B")

    session.execute(delete(PlayerAccount).where(PlayerAccount.name == "A"))

    assert session.scalars(select(AccountGroup.id)).all() == [group]
    remaining = select(PlayerAccount.name).join(AccountGroupMember, AccountGroupMember.account_id == PlayerAccount.id)
    assert session.scalars(remaining).all() == ["B"]
