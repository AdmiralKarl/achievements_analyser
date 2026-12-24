"""Syncs by hand in the queue area: add an account, sync a known one now, cancel, start again, import one or all games."""

import logging
import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Final

from achievements_analyser.core.game_enums import Language
from achievements_analyser.core.queue_control import QueueControl, QueueUnreachableError
from achievements_analyser.core.stores import QueueAdminStore, SyncActiveError, Transactions
from achievements_analyser.core.sync_dto import KnownAccount, SyncTarget
from achievements_analyser.core.sync_enums import SyncKind, SyncTrigger
from achievements_analyser.services.game_import_service import GameImportService

logger = logging.getLogger(__name__)


class InvalidProfileError(ValueError):
    """Neither a SteamID64 nor a link to a Steam profile."""


class InvalidAccountNameError(ValueError):
    pass


class AccountKnownError(Exception):
    def __init__(self, account: KnownAccount) -> None:
        super().__init__(f"The account is known as {account.account_id}")
        self.account = account


class UnknownAccountError(LookupError):
    pass


class UnknownSyncError(LookupError):
    pass


class UnknownAppError(LookupError):
    """Neither a game, nor a skipped app, nor a game that failed in a sync."""


class SyncEndedError(Exception):
    """The sync has ended already, there is nothing to cancel."""


@dataclass(slots=True, frozen=True)
class QueuedSync:
    sync_id: int
    # False: the queue could not be reached; the next run of beat starts the sync
    sent: bool


@dataclass(slots=True, frozen=True)
class ImportEffort:
    games: int
    seconds: int  # at least: as fast as the rate limit allows


class QueueAdminService:
    MAX_NAME_LENGTH: Final = 64
    STEAM_ID: Final = re.compile(r"7656119[0-9]{10}")
    PROFILE_URL: Final = re.compile(r"(?:https?://)?(?:www\.)?steamcommunity\.com/profiles/(7656119[0-9]{10})/?")
    # Steam allows 3 to 32 characters; the worker resolves the link (step [1])
    VANITY_URL: Final = re.compile(r"(?:https?://)?(?:www\.)?steamcommunity\.com/id/([A-Za-z0-9_-]{2,32})/?")

    def __init__(self, db: Transactions[QueueAdminStore], queue: QueueControl, calls_per_second: float) -> None:
        """`calls_per_second`: the limit for calls to the platform."""
        self._db = db
        self._queue = queue
        self._calls_per_second = calls_per_second

    @classmethod
    def profile_ref(cls, profile: str) -> str:
        """The SteamID64, or for a custom link the link in the form the worker resolves."""
        text = profile.strip()
        if cls.STEAM_ID.fullmatch(text):
            return text
        if match := cls.PROFILE_URL.fullmatch(text):
            return match.group(1)
        if match := cls.VANITY_URL.fullmatch(text):
            return f"https://steamcommunity.com/id/{match.group(1)}"
        raise InvalidProfileError("Neither a SteamID64 nor a link to a Steam profile")

    @classmethod
    def account_name(cls, name: str) -> str:
        """Without spaces around it; 1 to MAX_NAME_LENGTH characters and no control characters (e.g. NUL)."""
        text = name.strip()
        if not 1 <= len(text) <= cls.MAX_NAME_LENGTH or any(unicodedata.category(char) == "Cc" for char in text):
            raise InvalidAccountNameError("The name is empty, too long or has control characters")
        return text

    def add_account(self, requested_by: int, profile: str, name: str) -> QueuedSync:
        """Queue the first sync of a new account; it is saved by the sync, a private one too.

        A known account is only noticed here by its SteamID64; one given by a custom link is synced like a known one.
        """
        external_id, account_name = self.profile_ref(profile), self.account_name(name)
        with self._db() as store:
            known = store.find_account(external_id)
            if known is not None:
                raise AccountKnownError(known)
            sync_id = store.add_account_sync(external_id, None, account_name, requested_by)
        return QueuedSync(sync_id, self._start_queue())

    def sync_account(self, requested_by: int, account_id: int) -> QueuedSync:
        """Queue a sync of a known account; manual syncs run before scheduled ones."""
        with self._db() as store:
            external_id = store.account_external_id(account_id)
            if external_id is None:
                raise UnknownAccountError(f"No account {account_id}")
            sync_id = store.add_account_sync(external_id, account_id, None, requested_by)
        return QueuedSync(sync_id, self._start_queue())

    def delete_account(self, account_id: int) -> None:
        """With what is stored of it. Not while a sync of it waits or runs (SyncActiveError): its tasks would fail."""
        with self._db() as store:
            if not store.delete_account(account_id):
                raise UnknownAccountError(f"No account {account_id}")

    def delete_unowned_games(self) -> int:
        """Games no account owns; how many were deleted. A sync that brings one back stores it anew."""
        with self._db() as store:
            return store.delete_unowned_games()

    def cancel(self, sync_id: int) -> None:
        """Games stored by then stay. A scheduled account is queued again by the next run of the schedule."""
        with self._db() as store:
            target = self._target(store, sync_id)
            if not store.cancel(sync_id):
                raise SyncEndedError(f"Sync {sync_id} has ended already")
        if target.kind.takes_turns:
            # The queue does not notice by itself that no sync runs any more
            self._start_queue()

    def retry(self, requested_by: int, sync_id: int) -> QueuedSync:
        """Start an ended sync once more, as a new manual one."""
        with self._db() as store:
            target = self._target(store, sync_id)
            if not target.status.has_ended:
                raise SyncActiveError(f"Sync {sync_id} waits or runs still")
            match target.kind:
                case SyncKind.ACCOUNT:
                    new_id = self._add_again(store, target, requested_by)
                case SyncKind.ALL_GAMES:
                    new_id = store.add_all_games_sync(requested_by)
                case SyncKind.PERCENTAGES:
                    new_id = store.add_percentages_sync(SyncTrigger.MANUAL, requested_by)
                case SyncKind.GAME:
                    new_id = None
        if new_id is not None:
            return QueuedSync(new_id, self._start_queue())
        if target.app_id is None:
            raise ValueError(f"A game sync without app_id: {target}")
        return self.import_game(requested_by, target.app_id)

    def import_game(self, requested_by: int, app_id: int) -> QueuedSync:
        """Import the game again (store data, achievements, percentages), in its own queue before any account sync.

        Raises QueueUnreachableError; the sync is failed then, nobody would ever start it.
        """
        with self._db() as store:
            if not store.knows_app(app_id):
                raise UnknownAppError(f"App {app_id} is not known")
            sync_id = store.add_game_sync(app_id, requested_by)
        try:
            self._queue.import_game(sync_id)
        except QueueUnreachableError:
            with self._db() as store:
                store.fail_waiting(sync_id, "the task queue was not reachable")
            raise
        return QueuedSync(sync_id, sent=True)

    def import_all_games(self, requested_by: int) -> QueuedSync:
        """Queue a full import of every stored game; it takes its turn among the manual account syncs."""
        with self._db() as store:
            sync_id = store.add_all_games_sync(requested_by)
        return QueuedSync(sync_id, self._start_queue())

    def all_games_effort(self) -> ImportEffort:
        with self._db() as store:
            games = store.count_games()
        calls = games * GameImportService.API_CALLS_PER_LANGUAGE * len(Language)
        return ImportEffort(games, math.ceil(calls / self._calls_per_second))

    @staticmethod
    def _target(store: QueueAdminStore, sync_id: int) -> SyncTarget:
        target = store.sync_target(sync_id)
        if target is None:
            raise UnknownSyncError(f"No sync {sync_id}")
        return target

    @staticmethod
    def _add_again(store: QueueAdminStore, target: SyncTarget, requested_by: int) -> int:
        if target.external_id is None:
            raise ValueError(f"An account sync without external_id: {target}")
        account_id = target.account_id
        if account_id is None:
            # A new account may have been saved since, e.g. by a sync that failed later
            known = store.find_account(target.external_id)
            account_id = None if known is None else known.account_id
        name = target.new_account_name if account_id is None else None
        if account_id is None and name is None:
            # A sync of a known account that was deleted since; without a name it would fail
            raise UnknownAccountError(f"The account {target.external_id} was deleted")
        return store.add_account_sync(target.external_id, account_id, name, requested_by)

    def _start_queue(self) -> bool:
        # After the commit: the worker must see the new row
        try:
            self._queue.start_next_sync()
        except QueueUnreachableError as error:
            logger.warning("The queue was not started, beat will: %s", error)
            return False
        return True
