"""Syncs a player account (profile, owned games, unlocked achievements) in steps a task queue can run.

    sync_profile(ref, name)                         -> AccountSyncPlan
      ├─ in parallel: GameImportService.import_game  for games_to_import and games_to_update
      └─ then, one task per game: link_game(account_id, app_id, playtime)  for games_to_link

Every step runs in its own transaction, can be repeated safely and takes and returns only simple values.
The game import is a separate building block (game_import.py); this service never imports games itself.
"""

import logging
from collections.abc import Collection, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final, Optional, Protocol

from achievements_analyser.account_dto import (
    AccountProfile,
    AccountSyncPlan,
    AchievementUnlock,
    GameLink,
    OwnedGameEntry,
    OwnedGameState,
)
from achievements_analyser.crawler.steam_account_client import AchievementsHiddenError, GamesHiddenError
from achievements_analyser.database.account_repository import AccountStore
from achievements_analyser.game_enums import AchievementsStatus, Platform

logger = logging.getLogger(__name__)


class PlayerAccountApi(Protocol):
    """What the account sync needs from a platform. SteamAccountClient is the implementation for Steam."""

    @property
    def platform(self) -> Platform: ...

    def resolve_account_id(self, ref: str) -> str:
        """The platform's account id for an id or profile URL. Raises ValueError for anything else."""
        ...

    def fetch_profile(self, external_id: str) -> AccountProfile: ...

    def fetch_owned_games(self, external_id: str) -> tuple[OwnedGameEntry, ...]:
        """Raises GamesHiddenError if the account hides its games."""
        ...

    def fetch_unlocked_achievements(self, external_id: str, app_id: int) -> tuple[AchievementUnlock, ...]:
        """Raises AchievementsHiddenError if the platform does not show them (e.g. a private profile)."""
        ...


class LinkResult(StrEnum):
    """Outcome of link_game, so the task queue knows what to do next."""

    GAME_MISSING = "game_missing"  # game not in the database (import skipped or failed); nothing stored
    LINKED = "linked"  # owned game stored, no achievements fetched (none to fetch, or still current)
    UNLOCKS_UPDATED = "unlocks_updated"  # unlocked achievements fetched and stored
    # The platform reports unlocked achievements the database does not know: the game's schema changed.
    # Only achievements_status SCHEMA_OUTDATED is stored; run import_game(app_id) and then link_game again.
    SCHEMA_OUTDATED = "schema_outdated"
    # Owned game stored, but the platform hides the achievements (e.g. a private profile): achievements_status
    # HIDDEN, unlocks of an earlier fetch stay. The next sync asks again; not an error, retrying now makes no sense.
    ACHIEVEMENTS_HIDDEN = "achievements_hidden"


class AccountSyncService:
    DEFAULT_GAME_MAX_AGE: Final = timedelta(days=7)
    # A skipped app can change (back in the store, new achievements), so it is checked again after a while
    DEFAULT_SKIP_MAX_AGE: Final = timedelta(days=30)
    # Unlocks are fetched again when the playtime changed or after this time. The playtime alone is not enough:
    # a player can keep it private, then Steam reports 0 and it never changes.
    DEFAULT_UNLOCKS_MAX_AGE: Final = timedelta(days=30)

    def __init__(
        self,
        api: PlayerAccountApi,
        store: AccountStore,
        game_max_age: timedelta = DEFAULT_GAME_MAX_AGE,
        skip_max_age: timedelta = DEFAULT_SKIP_MAX_AGE,
        unlocks_max_age: timedelta = DEFAULT_UNLOCKS_MAX_AGE,
    ) -> None:
        self._api = api
        self._store = store
        self._game_max_age = game_max_age
        self._skip_max_age = skip_max_age
        self._unlocks_max_age = unlocks_max_age

    def sync_profile(self, ref: str, name: Optional[str] = None) -> AccountSyncPlan:
        """Create or update the account and work out which games the follow-up tasks have to handle.

        `name` is needed for a new account; for a known one, None keeps the stored name.
        Writes no owned games: a game may not be in the database yet, link_game does that.
        """
        platform = self._api.platform
        external_id = self._api.resolve_account_id(ref)
        if name is None and self._store.find_account(platform, external_id) is None:
            raise ValueError(f"A new account needs a name ({platform} {external_id})")
        profile = self._api.fetch_profile(external_id)

        try:
            games = self._api.fetch_owned_games(external_id)
        except GamesHiddenError:
            account_id = self._store.save_account(platform, replace(profile, is_public=False), name)
            logger.info("Account %s: games are hidden", account_id)
            return AccountSyncPlan(account_id=account_id, games_hidden=True, games_to_import=(), games_to_update=(), games_to_link=())

        account_id = self._store.save_account(platform, profile, name)
        app_ids = [game.app_id for game in games]
        recently_skipped = self._recently_skipped(app_ids)
        plan = self._plan(account_id, games, self._store.get_owned_games(account_id), self._store.game_ages(app_ids), recently_skipped)
        logger.info(
            "Account %s: %d games, %d to import, %d to update, %d to link, %d skipped recently",
            account_id, len(games), len(plan.games_to_import), len(plan.games_to_update), len(plan.games_to_link), len(recently_skipped),
        )
        return plan

    def link_game(self, account_id: int, app_id: int, playtime_minutes: int) -> LinkResult:
        """Store that the account owns the game and, if needed, fetch its unlocked achievements.

        Fetched regardless of the playtime: 0 can also mean a private playtime (Steam then reports 0).
        """
        names = self._store.achievement_names(app_id)
        if names is None:
            return LinkResult.GAME_MISSING

        before = self._store.get_owned_game(account_id, app_id)
        self._store.save_owned_game(account_id, app_id, playtime_minutes)
        if before is not None and not self._needs_fetch(before, playtime_minutes):
            return LinkResult.LINKED
        if not names:
            # Nothing to fetch; marked as fetched, so the game is only linked again once the unlocks are too old
            self._store.save_unlocks(account_id, app_id, (), playtime_minutes)
            return LinkResult.LINKED

        try:
            unlocks = self._api.fetch_unlocked_achievements(self._store.get_external_id(account_id), app_id)
        except AchievementsHiddenError:
            logger.info("Account %s, game %s: achievements hidden", account_id, app_id)
            self._store.save_achievements_status(account_id, app_id, AchievementsStatus.HIDDEN)
            return LinkResult.ACHIEVEMENTS_HIDDEN
        unknown = {unlock.api_name for unlock in unlocks} - names
        if unknown:
            logger.info("Account %s, game %s: unknown achievements %s, schema outdated", account_id, app_id, sorted(unknown))
            self._store.save_achievements_status(account_id, app_id, AchievementsStatus.SCHEMA_OUTDATED)
            return LinkResult.SCHEMA_OUTDATED
        self._store.save_unlocks(account_id, app_id, unlocks, playtime_minutes)
        return LinkResult.UNLOCKS_UPDATED

    def _plan(
        self,
        account_id: int,
        games: tuple[OwnedGameEntry, ...],
        stored: Mapping[int, OwnedGameState],
        game_ages: Mapping[int, datetime],
        recently_skipped: frozenset[int],
    ) -> AccountSyncPlan:
        """Recently skipped apps are neither imported nor updated, but still linked: a stored game can be skipped
        later (e.g. removed from the store), and link_game answers GAME_MISSING without asking the platform.
        """
        # Only compared, never stored, so Python's clock is fine here (CONVENTIONS.md §11 is about stored times)
        oldest_allowed = datetime.now(UTC) - self._game_max_age
        to_fetch = [game.app_id for game in games if game.app_id not in recently_skipped]
        return AccountSyncPlan(
            account_id=account_id,
            games_hidden=False,
            games_to_import=tuple(sorted(app_id for app_id in to_fetch if app_id not in game_ages)),
            games_to_update=tuple(sorted(app_id for app_id in to_fetch if app_id in game_ages and game_ages[app_id] < oldest_allowed)),
            games_to_link=tuple(
                GameLink(app_id=game.app_id, playtime_minutes=game.playtime_minutes)
                for game in sorted(games, key=lambda game: game.app_id)
                if self._needs_link(stored.get(game.app_id), game.playtime_minutes)
            ),
        )

    def _recently_skipped(self, app_ids: Collection[int]) -> frozenset[int]:
        oldest_allowed = datetime.now(UTC) - self._skip_max_age
        return frozenset(app_id for app_id, checked_at in self._store.skip_ages(app_ids).items() if checked_at >= oldest_allowed)

    def _needs_link(self, state: Optional[OwnedGameState], playtime_minutes: int) -> bool:
        if state is None or state.playtime_minutes != playtime_minutes:
            return True
        return self._needs_fetch(state, playtime_minutes)

    def _needs_fetch(self, state: OwnedGameState, playtime_minutes: int) -> bool:
        """Whether the stored unlocks are not current: never fetched, last attempt failed (hidden, schema
        outdated), playtime changed, or fetched too long ago."""
        if state.achievements_status is not AchievementsStatus.FETCHED or state.achievements_fetched_at is None:
            return True
        if state.achievements_playtime != playtime_minutes:
            return True
        # Only compared, never stored, so Python's clock is fine here (CONVENTIONS.md §11 is about stored times)
        return state.achievements_fetched_at < datetime.now(UTC) - self._unlocks_max_age
