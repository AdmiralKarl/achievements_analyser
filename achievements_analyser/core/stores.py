"""What the services need from the database, and the errors it raises. The repositories implement it.

Imports no SQLAlchemy, so the services do not load it.
"""

from collections.abc import Collection, Mapping
from contextlib import AbstractContextManager
from datetime import datetime, timedelta
from typing import Optional, Protocol

from achievements_analyser.core.account_dto import AccountProfile, AchievementUnlock, OwnedGameState, Privacy
from achievements_analyser.core.account_enums import AchievementsStatus, Platform
from achievements_analyser.core.game_dto import GameSchema, SchemaState, SkippedApp, StoreItem
from achievements_analyser.core.sync_dto import GameOutcome, KnownAccount, PlannedWork, StartedSync, SyncTarget
from achievements_analyser.core.sync_enums import SyncStatus, SyncTrigger


class Transactions[StoreT](Protocol):
    """Opens a short transaction: `with self._db() as store:`. Never ask the platform while one is open."""

    def __call__(self) -> AbstractContextManager[StoreT]:
        """Commits when the block ends without an exception, rolls back otherwise."""
        ...


class GameNotFoundError(LookupError):
    """The game is not in the database."""


class AccountNameMissingError(ValueError):
    """A new account cannot be saved without a name."""


class GameStore(Protocol):
    """What the game import needs from the database."""

    def get_schema_state(self, app_id: int) -> Optional[SchemaState]:
        """The stored schema state, or None if the game is not in the database yet."""
        ...

    def save_game(self, schema: GameSchema, store_item: StoreItem) -> None:
        """Create the game or update everything: store data, sets, achievements, texts and percentages."""
        ...

    def save_store_item(self, store_item: StoreItem) -> None:
        """Only update the store data (type, release, names, descriptions) of a stored game.

        Raises GameNotFoundError if the game is not in the database.
        """
        ...

    def note_percentages_check(self, app_id: int) -> None:
        """Set percentages_checked_at to now. Does nothing if the game is not in the database."""
        ...

    def update_percentages(
        self, app_id: int, percentages: Mapping[str, float], display_orders: Mapping[str, int], *, game_fetched: bool
    ) -> None:
        """Only update the global percentages and display orders (both by api_name) of a game whose schema is unchanged.

        The display order is written here too, so that achievements stored before migration 0010 get it on the next
        sync without a full import (and in case a developer reorders achievements without a new schema).
        `game_fetched`: the store data is up to date too, so last_fetched_at becomes now.

        Raises GameNotFoundError if the game is not in the database.
        """
        ...

    def save_skipped_app(self, skipped: SkippedApp) -> None:
        """Note that the import does not store the app, or update the note; checked_at becomes now."""
        ...

    def delete_skipped_app(self, app_id: int) -> None:
        """Forget that the app was skipped (it was imported now). Does nothing if it was not skipped."""
        ...


class AccountStore(Protocol):
    """What the account sync needs from the database."""

    def save_account(self, platform: Platform, profile: AccountProfile, privacy: Privacy, name: Optional[str]) -> int:
        """Create or update the account and return its id. `name` only names a new account: a known one keeps its name,
        also if it was added again under another (e.g. by a profile link that turned out to be a known account).

        Raises AccountNameMissingError if the account is new and `name` is None.
        """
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

    def save_owned_game(self, account_id: int, app_id: int, playtime_minutes: int) -> None:
        """Create or update the link between account and game (upsert). The game must be in the database."""
        ...

    def save_unlocks(self, account_id: int, app_id: int, unlocks: Collection[AchievementUnlock], playtime_minutes: int) -> None:
        """Add new unlocks, update the time of known ones (never to None), and note that the unlocks are current for this playtime.

        Upserts, so two overlapping runs do not fail on each other's rows.

        The owned game must exist (save_owned_game). Every api_name must belong to the game.
        Sets achievements_status to FETCHED.
        """
        ...

    def save_achievements_status(self, account_id: int, app_id: int, status: AchievementsStatus) -> None:
        """Note why the unlocks could not be fetched. The unlocks of an earlier fetch stay, and so does its time.

        The owned game must exist (save_owned_game). For FETCHED use save_unlocks.
        """
        ...


class SyncStore(Protocol):
    """What the queue of syncs needs from the database (sync_run, sync_failed_game)."""

    def start_next(self, celery_id: str) -> Optional[StartedSync]:
        """Set the next waiting sync that takes turns (SyncKind.takes_turns) to running, manual ones first, or None if one runs
        already or none waits."""
        ...

    def start_game(self, sync_id: int, celery_id: str) -> Optional[int]:
        """Set a waiting single-game sync to running and return its app_id. A running one only for the same
        celery_id (a retry or a redelivery); None otherwise."""
        ...

    def stored_games(self) -> tuple[int, ...]:
        """The app ids of every game in the database."""
        ...

    def count_owned_games(self) -> int:
        """How many stored games at least one account owns."""
        ...

    def percentages_due(self, not_checked_for: timedelta, limit: int) -> tuple[int, ...]:
        """The owned games whose percentages were not checked for that long, the longest ago first."""
        ...

    def add_percentages_sync(self, trigger: SyncTrigger, requested_by: Optional[int]) -> int:
        """Add a waiting fetch of the percentages and return its id. Raises SyncActiveError if one waits or runs."""
        ...

    def set_plan(self, sync_id: int, account_id: Optional[int], work: PlannedWork) -> None:
        """Note the account (it may be new; None for all games) and how many games the sync handles, imports and links."""
        ...

    def add_reimport(self, sync_id: int) -> None:
        """A link found the stored game outdated: one more import than planned."""
        ...

    def add_outcome(self, sync_id: int, outcome: GameOutcome) -> None:
        """Add to the counters in one statement, so game tasks running at once do not overwrite each other.

        A failed game is noted in sync_failed_game too.
        """
        ...

    def is_running(self, sync_id: int) -> bool: ...

    def note_progress(self, sync_id: int) -> None:
        """Set last_progress_at of a running sync to now; add_outcome, set_plan and add_reimport do it on their own."""
        ...

    def abort_stalled(self, no_progress_for: timedelta, error: str) -> int:
        """Abort every running sync without progress for longer than `no_progress_for`. Returns how many."""
        ...

    def end(self, sync_id: int, status: SyncStatus, error: Optional[str]) -> bool:
        """End a running sync; False if it is not running (ended already, e.g. aborted)."""
        ...

    def enqueue_due(self, interval: timedelta) -> int:
        """Add a waiting scheduled sync for every account without a finished sync within `interval`,
        unless it waits or runs already. Returns how many were added."""
        ...

    def delete_ended_before(self, age: timedelta) -> int:
        """Delete the syncs that ended longer than `age` ago, with their failed games. Returns how many."""
        ...

    def delete_flawless_percentages_before(self, age: timedelta) -> int:
        """Delete the fetches of the percentages that ended longer than `age` ago without any failure. Returns how many."""
        ...


class SyncActiveError(Exception):
    """A sync of the same account or game, or of the same kind without a target, waits or runs already."""


class ChangedMeanwhileError(Exception):
    """A sync changed the same rows at the same moment; trying again helps."""


class QueueAdminStore(Protocol):
    """What the queue area needs from the database to start syncs by hand."""

    def find_account(self, external_id: str) -> Optional[KnownAccount]: ...

    def account_external_id(self, account_id: int) -> Optional[str]: ...

    def delete_account(self, account_id: int) -> bool:
        """With what is stored of it; False if it does not exist. Raises SyncActiveError if a sync of it waits or runs."""
        ...

    def add_account_sync(
        self, external_id: str, account_id: Optional[int], new_account_name: Optional[str], requested_by: int
    ) -> int:
        """Add a waiting manual account sync and return its id. Raises SyncActiveError."""
        ...

    def sync_target(self, sync_id: int) -> Optional[SyncTarget]: ...

    def cancel(self, sync_id: int) -> bool:
        """Cancel a waiting or running sync; False if it has ended already."""
        ...

    def knows_app(self, app_id: int) -> bool:
        """Whether the app is a game, a skipped app or a game that failed in a sync."""
        ...

    def delete_unowned_games(self) -> int:
        """Delete the stored games no account owns, with their achievements and texts; return how many."""
        ...

    def add_game_sync(self, app_id: int, requested_by: int) -> int:
        """Add a waiting single-game sync and return its id. Raises SyncActiveError if one of the app waits or runs."""
        ...

    def add_all_games_sync(self, requested_by: int) -> int:
        """Add a waiting import of all games and return its id. Raises SyncActiveError if one waits or runs."""
        ...

    def add_percentages_sync(self, trigger: SyncTrigger, requested_by: Optional[int]) -> int:
        """Add a waiting fetch of the percentages and return its id. Raises SyncActiveError if one waits or runs."""
        ...

    def count_games(self) -> int:
        """How many games are in the database."""
        ...

    def fail_waiting(self, sync_id: int, error: str) -> None:
        """End a sync that never started, e.g. because it could not be sent."""
        ...
