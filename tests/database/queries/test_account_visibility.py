"""The rule whose stored data other web users see (G4), against a real PostgreSQL test container. Needs Docker."""

from typing import Optional

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import AccountVisibility
from achievements_analyser.core.game_enums import Platform
from achievements_analyser.database.models.game_models import PlayerAccount
from achievements_analyser.database.queries.account_visibility import public_accounts, visibility

pytestmark = pytest.mark.db

# is_public, game_details_public → visibility
CASES: dict[tuple[bool, Optional[bool]], AccountVisibility] = {
    (True, True): AccountVisibility.PUBLIC,
    (True, False): AccountVisibility.GAME_DETAILS_HIDDEN,
    (True, None): AccountVisibility.UNKNOWN,
    (False, True): AccountVisibility.PROFILE_PRIVATE,
    (False, False): AccountVisibility.PROFILE_PRIVATE,
    (False, None): AccountVisibility.PROFILE_PRIVATE,
}


def _add_accounts(session: Session) -> dict[tuple[bool, Optional[bool]], int]:
    accounts = {
        case: PlayerAccount(
            platform=Platform.STEAM, external_id=str(number), name=str(number), display_name="x",
            is_public=case[0], game_details_public=case[1],
        )
        for number, case in enumerate(CASES)
    }
    session.add_all(accounts.values())
    session.flush()
    return {case: account.id for case, account in accounts.items()}


def test_visibility_of_every_combination(session: Session) -> None:
    ids = _add_accounts(session)

    rows = dict(session.execute(select(PlayerAccount.id, visibility())).all())

    assert {case: AccountVisibility(rows[account_id]) for case, account_id in ids.items()} == CASES


def test_only_public_accounts_count(session: Session) -> None:
    ids = _add_accounts(session)

    counted = set(session.scalars(select(PlayerAccount.id).where(public_accounts())))

    assert counted == {ids[True, True]}


def test_members_count_only_if_public(session: Session) -> None:
    ids = _add_accounts(session)
    members = [ids[True, True], ids[True, None]]

    assert set(session.scalars(select(PlayerAccount.id).where(public_accounts(members)))) == {ids[True, True]}
    assert set(session.scalars(select(PlayerAccount.id).where(public_accounts([ids[True, None]])))) == set()
