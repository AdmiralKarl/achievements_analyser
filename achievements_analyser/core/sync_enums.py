"""Enums of the sync table (sync_run).

SyncKind, SyncStatus and SyncTrigger are stored as PostgreSQL ENUM types.
Adding a member to one of them needs a migration with: op.execute("ALTER TYPE <type> ADD VALUE '<value>'")
test_sync_enums_in_database_match_python_enums fails if it is missing.
"""

from enum import StrEnum


class SyncKind(StrEnum):
    ACCOUNT = "account"  # an account sync: profile, owned games, imports and links
    GAME = "game"  # a single game imported by hand
    ALL_GAMES = "all_games"  # a full import of every stored game
    PERCENTAGES = "percentages"  # the global percentages of the games whose turn it is

    @property
    def takes_turns(self) -> bool:
        """Waits until no other such sync runs; the others start at once."""
        return self is not SyncKind.GAME


class SyncStatus(StrEnum):
    WAITING = "waiting"
    RUNNING = "running"
    FINISHED = "finished"  # every game task ended; some of them may have failed
    FAILED = "failed"  # fetching the account or planning the sync failed
    ABORTED = "aborted"  # ran too long and was given up
    CANCELLED = "cancelled"  # stopped by hand; games stored by then stay

    @property
    def has_ended(self) -> bool:
        """Every status but waiting and running"""
        return self not in (SyncStatus.WAITING, SyncStatus.RUNNING)


class SyncTrigger(StrEnum):
    MANUAL = "manual"  # by a web user; runs before scheduled syncs
    SCHEDULE = "schedule"  # by beat


class SyncCounter(StrEnum):
    """A counter of sync_run; the value is the column name."""

    IMPORTED = "imported"
    UPDATED = "updated"
    LINKED = "linked"
    SKIPPED = "skipped"
    HIDDEN = "hidden"
    FAILED = "failed"


class GameStep(StrEnum):
    """Which step of a game a task ended, for the two progress bars."""

    IMPORT = "import"
    LINK = "link"
    # The import was skipped or failed, so the game is not linked
    LINK_DROPPED = "link_dropped"


class ProblemKind(StrEnum):
    """What went wrong with a game in the queue area (GameProblem); not stored."""

    FAILED = "failed"
    SKIPPED = "skipped"
