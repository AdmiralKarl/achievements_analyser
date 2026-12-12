"""Data classes of the sync table, passed between the layers (CONVENTIONS.md §4)."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Optional

from achievements_analyser.sync_enums import SyncKind, SyncStatus


class SyncCounter(StrEnum):
    """A counter of sync_run; the value is the column name."""

    IMPORTED = "imported"
    UPDATED = "updated"
    LINKED = "linked"
    SKIPPED = "skipped"
    HIDDEN = "hidden"
    FAILED = "failed"


@dataclass(slots=True, frozen=True)
class StartedSync:
    """An account sync that has just been set to running."""

    sync_id: int
    external_id: str
    new_account_name: Optional[str]  # only for an account that is not in the database yet


@dataclass(slots=True, frozen=True)
class GameOutcome:
    """What one game task adds to its sync."""

    app_id: int
    counter: Optional[SyncCounter]  # None: an earlier task of the same game counted it already
    ends_game: bool  # the last task of the game: adds to done
    reason: Optional[str] = None  # why the game failed; only with FAILED

    def __post_init__(self) -> None:
        if (self.counter is SyncCounter.FAILED) != (self.reason is not None):
            raise ValueError("A reason belongs to FAILED and only to FAILED")


@dataclass(slots=True, frozen=True)
class KnownAccount:
    account_id: int
    name: str


@dataclass(slots=True, frozen=True)
class SyncTarget:
    """What a sync is about, to start it once more."""

    kind: SyncKind
    status: SyncStatus
    external_id: Optional[str]
    account_id: Optional[int]
    new_account_name: Optional[str]
    app_id: Optional[int]
