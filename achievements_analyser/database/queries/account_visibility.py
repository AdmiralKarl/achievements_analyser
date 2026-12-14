"""Whose stored games and achievements other web users see (G4)."""

from collections.abc import Collection
from typing import Optional

from sqlalchemy import ColumnElement, and_, case

from achievements_analyser.core.account_enums import AccountVisibility
from achievements_analyser.database.models.account_models import PlayerAccount


def shows_games() -> ColumnElement[bool]:
    return and_(PlayerAccount.is_public.is_(True), PlayerAccount.game_details_public.is_(True))


def public_accounts(members: Optional[Collection[int]] = None) -> ColumnElement[bool]:
    """The accounts that lists and figures over all players are about; with `members` only these of them (a group, T12)."""
    shown = shows_games()
    return shown if members is None else and_(shown, PlayerAccount.id.in_(members))


def visibility() -> ColumnElement[str]:
    return case(
        (shows_games(), AccountVisibility.PUBLIC.value),
        (PlayerAccount.is_public.is_(False), AccountVisibility.PROFILE_PRIVATE.value),
        (PlayerAccount.game_details_public.is_(False), AccountVisibility.GAME_DETAILS_HIDDEN.value),
        else_=AccountVisibility.UNKNOWN.value,
    )
