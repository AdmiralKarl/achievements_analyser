"""Database access for player accounts, their games and unlocked achievements."""

from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Any, Optional, Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from achievements_analyser.account_dto import AccountProfile, AchievementUnlock, OwnedGameState
from achievements_analyser.database.models import (
    Achievement,
    Game,
    OwnedGame,
    PlayerAccount,
    SkippedApp,
    UnlockedAchievement,
)
from achievements_analyser.game_enums import AchievementsStatus, Platform


class AccountNotInDatabaseError(LookupError):
    """The player account is not in the database."""


class AccountStore(Protocol):
    """What the account sync needs from the database. AccountRepository is the real implementation."""

    def find_account(self, platform: Platform, external_id: str) -> Optional[int]:
        """The account id, or None if the account is not in the database yet."""
        ...

    def save_account(self, platform: Platform, profile: AccountProfile, name: Optional[str]) -> int:
        """Create or update the account and return its id. `name` None keeps the stored name.

        Raises ValueError if the account is new and `name` is None.
        """
        ...

    def get_external_id(self, account_id: int) -> str:
        """Raises AccountNotInDatabaseError if there is no such account."""
        ...

    def get_owned_games(self, account_id: int) -> Mapping[int, OwnedGameState]:
        """The stored games of the account by app id."""
        ...

    def game_ages(self, app_ids: Collection[int]) -> Mapping[int, datetime]:
        """last_fetched_at of those games that are in the database."""
        ...

    def skip_ages(self, app_ids: Collection[int]) -> Mapping[int, datetime]:
        """checked_at of those apps the game import skipped (skipped_app)."""
        ...

    def achievement_names(self, app_id: int) -> Optional[frozenset[str]]:
        """api_names of the game's achievements, or None if the game is not in the database."""
        ...

    def get_owned_game(self, account_id: int, app_id: int) -> Optional[OwnedGameState]:
        ...

    def save_owned_game(self, account_id: int, app_id: int, playtime_minutes: int) -> None:
        """Create or update the link between account and game. The game must be in the database."""
        ...

    def save_unlocks(self, account_id: int, app_id: int, unlocks: Collection[AchievementUnlock], playtime_minutes: int) -> None:
        """Add new unlocks, update the time of known ones (never to None), and note that the unlocks are current for this playtime.

        The owned game must exist (save_owned_game). Every api_name must belong to the game.
        Sets achievements_status to FETCHED.
        """
        ...

    def save_achievements_status(self, account_id: int, app_id: int, status: AchievementsStatus) -> None:
        """Note why the unlocks could not be fetched. The unlocks of an earlier fetch stay, and so does its time.

        The owned game must exist (save_owned_game). For FETCHED use save_unlocks.
        """
        ...


class AccountRepository:
    """New rows are created, existing rows are updated in place, nothing is deleted. Committing is up to the caller."""

    def __init__(self, db_session: Session) -> None:
        self._db_session = db_session

    def find_account(self, platform: Platform, external_id: str) -> Optional[int]:
        return self._db_session.scalar(
            select(PlayerAccount.id).where(PlayerAccount.platform == platform, PlayerAccount.external_id == external_id)
        )

    def save_account(self, platform: Platform, profile: AccountProfile, name: Optional[str]) -> int:
        account = self._db_session.scalars(
            select(PlayerAccount).where(PlayerAccount.platform == platform, PlayerAccount.external_id == profile.external_id)
        ).one_or_none()
        if account is None:
            if name is None:
                raise ValueError(f"A new account needs a name ({platform} {profile.external_id})")
            # last_fetched_at comes from the server_default
            account = PlayerAccount(
                platform=platform,
                external_id=profile.external_id,
                name=name,
                display_name=profile.display_name,
                is_public=profile.is_public,
                last_logoff=profile.last_logoff,
                avatar_url=profile.avatar_url,
            )
            self._db_session.add(account)
        else:
            self._assign(
                account,
                display_name=profile.display_name,
                is_public=profile.is_public,
                last_logoff=profile.last_logoff,
                avatar_url=profile.avatar_url,
            )
            if name is not None:
                self._assign(account, name=name)
            account.last_fetched_at = func.now()
        self._db_session.flush()
        return account.id

    def get_external_id(self, account_id: int) -> str:
        external_id = self._db_session.scalar(select(PlayerAccount.external_id).where(PlayerAccount.id == account_id))
        if external_id is None:
            raise AccountNotInDatabaseError(f"Account {account_id} is not in the database")
        return external_id

    def get_owned_games(self, account_id: int) -> Mapping[int, OwnedGameState]:
        rows = self._db_session.execute(
            select(
                OwnedGame.app_id,
                OwnedGame.playtime_minutes,
                OwnedGame.achievements_playtime,
                OwnedGame.achievements_status,
                OwnedGame.achievements_fetched_at,
            ).where(OwnedGame.account_id == account_id)
        )
        return {
            row.app_id: OwnedGameState(
                playtime_minutes=row.playtime_minutes,
                achievements_playtime=row.achievements_playtime,
                achievements_status=row.achievements_status,
                achievements_fetched_at=row.achievements_fetched_at,
            )
            for row in rows
        }

    def game_ages(self, app_ids: Collection[int]) -> Mapping[int, datetime]:
        rows = self._db_session.execute(select(Game.app_id, Game.last_fetched_at).where(Game.app_id.in_(app_ids)))
        return {row.app_id: row.last_fetched_at for row in rows}

    def skip_ages(self, app_ids: Collection[int]) -> Mapping[int, datetime]:
        rows = self._db_session.execute(select(SkippedApp.app_id, SkippedApp.checked_at).where(SkippedApp.app_id.in_(app_ids)))
        return {row.app_id: row.checked_at for row in rows}

    def achievement_names(self, app_id: int) -> Optional[frozenset[str]]:
        if self._db_session.get(Game, app_id) is None:
            return None
        return frozenset(self._db_session.scalars(select(Achievement.api_name).where(Achievement.app_id == app_id)))

    def get_owned_game(self, account_id: int, app_id: int) -> Optional[OwnedGameState]:
        owned = self._db_session.get(OwnedGame, (account_id, app_id))
        if owned is None:
            return None
        return OwnedGameState(
            playtime_minutes=owned.playtime_minutes,
            achievements_playtime=owned.achievements_playtime,
            achievements_status=owned.achievements_status,
            achievements_fetched_at=owned.achievements_fetched_at,
        )

    def save_owned_game(self, account_id: int, app_id: int, playtime_minutes: int) -> None:
        owned = self._db_session.get(OwnedGame, (account_id, app_id))
        if owned is None:
            self._db_session.add(OwnedGame(account_id=account_id, app_id=app_id, playtime_minutes=playtime_minutes))
        else:
            self._assign(owned, playtime_minutes=playtime_minutes)
        self._db_session.flush()

    def save_unlocks(self, account_id: int, app_id: int, unlocks: Collection[AchievementUnlock], playtime_minutes: int) -> None:
        owned = self._db_session.get(
            OwnedGame, (account_id, app_id), options=[selectinload(OwnedGame.unlocked_achievements)]
        )
        if owned is None:
            raise LookupError(f"Account {account_id} does not own game {app_id} in the database")
        existing = {unlock.api_name: unlock for unlock in owned.unlocked_achievements}
        for unlock in unlocks:
            row = existing.get(unlock.api_name)
            if row is None:
                owned.unlocked_achievements.append(UnlockedAchievement(api_name=unlock.api_name, unlocked_at=unlock.unlocked_at))
            elif unlock.unlocked_at is not None:
                # Steam sometimes reports no time (0); a time known from an earlier fetch stays
                self._assign(row, unlocked_at=unlock.unlocked_at)
        self._assign(owned, achievements_playtime=playtime_minutes, achievements_status=AchievementsStatus.FETCHED)
        owned.achievements_fetched_at = func.now()
        self._db_session.flush()

    def save_achievements_status(self, account_id: int, app_id: int, status: AchievementsStatus) -> None:
        if status is AchievementsStatus.FETCHED:
            raise ValueError("FETCHED is set by save_unlocks, together with the unlocks")
        owned = self._db_session.get(OwnedGame, (account_id, app_id))
        if owned is None:
            raise LookupError(f"Account {account_id} does not own game {app_id} in the database")
        self._assign(owned, achievements_status=status)
        self._db_session.flush()

    @staticmethod
    def _assign(row: Any, **values: Any) -> None:
        """Set only attributes whose value differs, so unchanged rows stay untouched."""
        for name, value in values.items():
            if getattr(row, name) != value:
                setattr(row, name, value)
