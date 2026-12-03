"""Conditions on PlayerAccount that several repositories share: whose achievements can be seen on the platform."""

from collections.abc import Collection
from typing import Optional

from sqlalchemy import ColumnElement, and_, exists, select

from achievements_analyser.database.models import Achievement, OwnedGame, PlayerAccount
from achievements_analyser.game_enums import AchievementsStatus


def public_accounts(members: Optional[Collection[int]] = None) -> ColumnElement[bool]:
    """The accounts that lists and figures over all players are about; with `members` only these of them (a group, T12)."""
    public = PlayerAccount.is_public.is_(True)
    return public if members is None else and_(public, PlayerAccount.id.in_(members))


def hides_achievements() -> ColumnElement[bool]:
    """AccountInfo.hides_achievements. is_public only covers the profile page (Steam's communityvisibilitystate)."""
    games = (
        select(OwnedGame.app_id)
        .where(
            OwnedGame.account_id == PlayerAccount.id,
            exists().where(Achievement.app_id == OwnedGame.app_id, Achievement.archived.is_(False)),
        )
        .correlate(PlayerAccount)
    )
    shown = games.where(OwnedGame.achievements_status != AchievementsStatus.HIDDEN)
    return and_(PlayerAccount.is_public.is_(True), games.exists(), ~shown.exists())
