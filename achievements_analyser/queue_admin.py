"""Starting syncs by hand in the queue area (T15): add an account, sync a known one now."""

import logging
import re
import unicodedata
from dataclasses import dataclass
from typing import Final

from achievements_analyser.queue_control import QueueControl, QueueUnreachableError
from achievements_analyser.stores import QueueAdminStore, Transactions
from achievements_analyser.sync_dto import KnownAccount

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


@dataclass(slots=True, frozen=True)
class QueuedSync:
    sync_id: int
    # False: the queue could not be reached; the next run of beat starts the sync
    sent: bool


class QueueAdminService:
    MAX_NAME_LENGTH: Final = 64
    STEAM_ID: Final = re.compile(r"7656119[0-9]{10}")
    PROFILE_URL: Final = re.compile(r"(?:https?://)?(?:www\.)?steamcommunity\.com/profiles/(7656119[0-9]{10})/?")
    # Steam allows 3 to 32 characters; the worker resolves the link (step [1])
    VANITY_URL: Final = re.compile(r"(?:https?://)?(?:www\.)?steamcommunity\.com/id/([A-Za-z0-9_-]{2,32})/?")

    def __init__(self, db: Transactions[QueueAdminStore], queue: QueueControl) -> None:
        self._db = db
        self._queue = queue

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

    def _start_queue(self) -> bool:
        # After the commit: the worker must see the new row
        try:
            self._queue.start_next_sync()
        except QueueUnreachableError as error:
            logger.warning("The queue was not started, beat will: %s", error)
            return False
        return True
