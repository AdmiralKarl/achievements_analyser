"""Syncs a player account (profile, owned games, unlocked achievements) in steps a task queue can run.

    fetch_account(ref)                              -> FetchedAccount   (only the platform, as a stranger sees it)
    plan_sync(fetched, name)                        -> AccountSyncPlan  (only the database)
      ├─ in parallel: GameImportService.import_game  for games_to_import and games_to_update
      └─ then, one task per game: link_game(account_id, external_id, link)  for games_to_link

The platform is never asked while a transaction is open. Every step can be repeated safely.
The game import is a separate building block (services/game_import_service.py); this service never imports games itself.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final, Optional

from achievements_analyser.core.account_dto import (
    AccountProfile,
    AchievementUnlock,
    OwnedGameEntry,
    OwnedGameState,
    Privacy,
)
from achievements_analyser.core.account_enums import AchievementsStatus
from achievements_analyser.core.platform_api import AchievementsHiddenError, GamesHiddenError, PlayerAccountApi
from achievements_analyser.core.stores import AccountStore, Transactions

logger = logging.getLogger(__name__)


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


# Taken and returned by the steps, so only simple values: the task queue serializes them
@dataclass(slots=True, frozen=True)
class FetchedAccount:
    """Result of fetch_account: what the platform tells about the account."""

    profile: AccountProfile
    privacy: Privacy
    games: Optional[tuple[OwnedGameEntry, ...]]  # None unless privacy.shows_games


@dataclass(slots=True, frozen=True)
class GameLink:
    """Input of one link_game task."""

    app_id: int
    playtime_minutes: int
    fetch_unlocks: bool  # the stored unlocks are not current (or there are none yet)


@dataclass(slots=True, frozen=True)
class AccountSyncPlan:
    """Result of plan_sync: the work the follow-up tasks have to do."""

    account_id: int
    external_id: str  # for link_game, which asks the platform without reading the account
    games_hidden: bool  # a stranger does not see the games (Privacy.shows_games); then all lists are empty
    games_to_import: tuple[int, ...]  # owned, not in the database yet (and not skipped recently)
    games_to_update: tuple[int, ...]  # owned, game data older than the allowed age (and not skipped recently)
    games_to_link: tuple[GameLink, ...]  # owned, new for the account or with changed playtime


class AccountSyncService:
    # Platform calls of fetch_account besides game_details_public: account id, profile, profile page, owned games
    FETCH_ACCOUNT_CALLS: Final = 4

    def __init__(
        self,
        api: PlayerAccountApi,
        db: Transactions[AccountStore],
        game_max_age: timedelta,
        # A skipped app can change (back in the store, new achievements), so it is checked again after a while
        skip_max_age: timedelta,
        # Unlocks are fetched again when the playtime changed or after this time. The playtime alone is not enough:
        # a player can keep it private, then Steam reports 0 and it never changes.
        unlocks_max_age: timedelta,
    ) -> None:
        self._api = api
        self._db = db
        self._game_max_age = game_max_age
        self._skip_max_age = skip_max_age
        self._unlocks_max_age = unlocks_max_age

    def fetch_account(self, ref: str) -> FetchedAccount:
        """Step [1]: profile and owned games, from the platform only.

        The games only if a stranger sees them: the API key's owner sees their own and their friends' games anyway.
        A private profile's games are not even asked for.
        """
        external_id = self._api.resolve_account_id(ref)
        profile = self._api.fetch_profile(external_id)
        page = self._api.fetch_profile_page(external_id)
        if not page.public:
            # Steam shows the logoff only to whoever sees the profile
            return FetchedAccount(replace(profile, last_logoff=None), Privacy(False, False), None)
        try:
            games = self._api.fetch_owned_games(external_id)
        except GamesHiddenError:
            return FetchedAccount(profile, Privacy(True, False), None)
        privacy = Privacy(True, True if page.shows_games else self._api.game_details_public(external_id, games))
        return FetchedAccount(profile, privacy, games if privacy.shows_games else None)

    def plan_sync(self, fetched: FetchedAccount, name: Optional[str] = None) -> AccountSyncPlan:
        """Step [2]: save the account and work out which games the follow-up tasks have to handle.

        Of an account whose games a stranger does not see, only name, picture and privacy are saved; what was stored
        before stays. `name` is needed for a new account (else AccountNameMissingError); a known one keeps its stored name.
        Writes no owned games: a game may not be in the database yet, link_game does that.
        """
        external_id = fetched.profile.external_id
        with self._db() as store:
            account_id = store.save_account(self._api.platform, fetched.profile, fetched.privacy, name)
            if fetched.games is None:
                logger.info("Account %s: games not shown to strangers (%s)", account_id, fetched.privacy)
                return AccountSyncPlan(account_id, external_id, games_hidden=True, games_to_import=(), games_to_update=(), games_to_link=())
            app_ids = [game.app_id for game in fetched.games]
            stored, game_ages, skip_ages = store.get_owned_games(account_id), store.game_ages(app_ids), store.skip_ages(app_ids)

        recently_skipped = self._recently_skipped(skip_ages)
        plan = self._plan(account_id, external_id, fetched.games, stored, game_ages, recently_skipped)
        logger.info(
            "Account %s: %d games, %d to import, %d to update, %d to link, %d skipped recently",
            account_id, len(fetched.games), len(plan.games_to_import), len(plan.games_to_update), len(plan.games_to_link),
            len(recently_skipped),
        )
        return plan

    def link_game(self, account_id: int, external_id: str, link: GameLink) -> LinkResult:
        """Step [6]: store that the account owns the game and, if the plan says so, its unlocked achievements.

        Reads the game's achievements first, so the platform is only asked if there is something to fetch.
        Writes as upserts, so a repeated or overlapping run leaves the same state.
        """
        with self._db() as store:
            names = store.achievement_names(link.app_id)
        if names is None:
            return LinkResult.GAME_MISSING

        unlocks: Optional[tuple[AchievementUnlock, ...]] = None
        hidden = False
        if link.fetch_unlocks and names:
            try:
                unlocks = self._api.fetch_unlocked_achievements(external_id, link.app_id)
            except AchievementsHiddenError:
                hidden = True

        with self._db() as store:
            # Read again: the game may have been imported or changed since
            names = store.achievement_names(link.app_id)
            if names is None:
                return LinkResult.GAME_MISSING
            store.save_owned_game(account_id, link.app_id, link.playtime_minutes)
            return self._save_unlocks(store, account_id, link, names, unlocks, hidden)

    def _save_unlocks(
        self, store: AccountStore, account_id: int, link: GameLink, names: frozenset[str],
        unlocks: Optional[tuple[AchievementUnlock, ...]], hidden: bool,
    ) -> LinkResult:
        app_id = link.app_id
        if not link.fetch_unlocks:
            return LinkResult.LINKED
        if hidden:
            logger.info("Account %s, game %s: achievements hidden", account_id, app_id)
            store.save_achievements_status(account_id, app_id, AchievementsStatus.HIDDEN)
            return LinkResult.ACHIEVEMENTS_HIDDEN
        if unlocks is None:
            if names:
                # The game got achievements after the first read; the next sync fetches them
                return LinkResult.LINKED
            # Nothing to fetch; marked as fetched, so the game is only linked again once the unlocks are too old
            store.save_unlocks(account_id, app_id, (), link.playtime_minutes)
            return LinkResult.LINKED
        unknown = {unlock.api_name for unlock in unlocks} - names
        if unknown:
            logger.info("Account %s, game %s: unknown achievements %s, schema outdated", account_id, app_id, sorted(unknown))
            store.save_achievements_status(account_id, app_id, AchievementsStatus.SCHEMA_OUTDATED)
            return LinkResult.SCHEMA_OUTDATED
        store.save_unlocks(account_id, app_id, unlocks, link.playtime_minutes)
        return LinkResult.UNLOCKS_UPDATED

    def _plan(
        self,
        account_id: int,
        external_id: str,
        games: tuple[OwnedGameEntry, ...],
        stored: Mapping[int, OwnedGameState],
        game_ages: Mapping[int, datetime],
        recently_skipped: frozenset[int],
    ) -> AccountSyncPlan:
        """Recently skipped apps are neither imported nor updated, but still linked: a stored game can be skipped
        later (e.g. removed from the store), and link_game answers GAME_MISSING without asking the platform.
        """
        # Only compared, never stored, so Python's clock is fine here (docs/conventions.md §11 is about stored times)
        oldest_allowed = datetime.now(UTC) - self._game_max_age
        to_fetch = [game.app_id for game in games if game.app_id not in recently_skipped]
        return AccountSyncPlan(
            account_id=account_id,
            external_id=external_id,
            games_hidden=False,
            games_to_import=tuple(sorted(app_id for app_id in to_fetch if app_id not in game_ages)),
            games_to_update=tuple(sorted(app_id for app_id in to_fetch if app_id in game_ages and game_ages[app_id] < oldest_allowed)),
            games_to_link=tuple(
                GameLink(
                    app_id=game.app_id,
                    playtime_minutes=game.playtime_minutes,
                    fetch_unlocks=self._needs_unlocks(stored.get(game.app_id), game.playtime_minutes),
                )
                for game in sorted(games, key=lambda game: game.app_id)
                if self._needs_link(stored.get(game.app_id), game.playtime_minutes)
            ),
        )

    def _recently_skipped(self, skip_ages: Mapping[int, datetime]) -> frozenset[int]:
        oldest_allowed = datetime.now(UTC) - self._skip_max_age
        return frozenset(app_id for app_id, checked_at in skip_ages.items() if checked_at >= oldest_allowed)

    def _needs_link(self, state: Optional[OwnedGameState], playtime_minutes: int) -> bool:
        if state is None or state.playtime_minutes != playtime_minutes:
            return True
        return self._needs_fetch(state, playtime_minutes)

    def _needs_unlocks(self, state: Optional[OwnedGameState], playtime_minutes: int) -> bool:
        """Fetched regardless of the playtime: 0 can also mean a private playtime (Steam then reports 0)."""
        return state is None or self._needs_fetch(state, playtime_minutes)

    def _needs_fetch(self, state: OwnedGameState, playtime_minutes: int) -> bool:
        """Whether the stored unlocks are not current: never fetched, last attempt failed (hidden, schema
        outdated), playtime changed, or fetched too long ago."""
        if state.achievements_status is not AchievementsStatus.FETCHED or state.achievements_fetched_at is None:
            return True
        if state.achievements_playtime != playtime_minutes:
            return True
        # Only compared, never stored, so Python's clock is fine here (docs/conventions.md §11 is about stored times)
        return state.achievements_fetched_at < datetime.now(UTC) - self._unlocks_max_age
