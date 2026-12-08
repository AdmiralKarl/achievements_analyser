"""Database access for player accounts, their games and unlocked achievements."""

from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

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
from achievements_analyser.stores import AccountNotInDatabaseError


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
        # Read with a query, not session.get: the writes below are Core statements and leave loaded objects stale
        row = self._db_session.execute(
            select(
                OwnedGame.playtime_minutes,
                OwnedGame.achievements_playtime,
                OwnedGame.achievements_status,
                OwnedGame.achievements_fetched_at,
            ).where(OwnedGame.account_id == account_id, OwnedGame.app_id == app_id)
        ).one_or_none()
        if row is None:
            return None
        return OwnedGameState(
            playtime_minutes=row.playtime_minutes,
            achievements_playtime=row.achievements_playtime,
            achievements_status=row.achievements_status,
            achievements_fetched_at=row.achievements_fetched_at,
        )

    def save_owned_game(self, account_id: int, app_id: int, playtime_minutes: int) -> None:
        values = insert(OwnedGame).values(account_id=account_id, app_id=app_id, playtime_minutes=playtime_minutes)
        self._db_session.execute(
            values.on_conflict_do_update(
                index_elements=[OwnedGame.account_id, OwnedGame.app_id],
                set_={OwnedGame.playtime_minutes: values.excluded.playtime_minutes},
                where=OwnedGame.playtime_minutes != values.excluded.playtime_minutes,
            )
        )

    def save_unlocks(self, account_id: int, app_id: int, unlocks: Collection[AchievementUnlock], playtime_minutes: int) -> None:
        # The owned game first: the unlocks reference it
        self._update_owned_game(
            account_id,
            app_id,
            achievements_playtime=playtime_minutes,
            achievements_status=AchievementsStatus.FETCHED,
            achievements_fetched_at=func.now(),
        )
        if not unlocks:
            return
        values = insert(UnlockedAchievement).values(
            [
                {"account_id": account_id, "app_id": app_id, "api_name": unlock.api_name, "unlocked_at": unlock.unlocked_at}
                for unlock in unlocks
            ]
        )
        self._db_session.execute(
            values.on_conflict_do_update(
                index_elements=[UnlockedAchievement.account_id, UnlockedAchievement.app_id, UnlockedAchievement.api_name],
                set_={UnlockedAchievement.unlocked_at: values.excluded.unlocked_at},
                # Steam sometimes reports no time (0); a time known from an earlier fetch stays
                where=values.excluded.unlocked_at.is_not(None)
                & UnlockedAchievement.unlocked_at.is_distinct_from(values.excluded.unlocked_at),
            )
        )

    def save_achievements_status(self, account_id: int, app_id: int, status: AchievementsStatus) -> None:
        if status is AchievementsStatus.FETCHED:
            raise ValueError("FETCHED is set by save_unlocks, together with the unlocks")
        self._update_owned_game(account_id, app_id, achievements_status=status)

    def _update_owned_game(self, account_id: int, app_id: int, **values: Any) -> None:
        updated = self._db_session.scalar(
            update(OwnedGame)
            .where(OwnedGame.account_id == account_id, OwnedGame.app_id == app_id)
            .values(**values)
            .returning(OwnedGame.app_id)
        )
        if updated is None:
            raise LookupError(f"Account {account_id} does not own game {app_id} in the database")

    @staticmethod
    def _assign(row: Any, **values: Any) -> None:
        """Set only attributes whose value differs, so unchanged rows stay untouched."""
        for name, value in values.items():
            if getattr(row, name) != value:
                setattr(row, name, value)
