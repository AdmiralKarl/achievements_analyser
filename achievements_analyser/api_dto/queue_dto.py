"""The queue area."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.api_dto.api_dto import ApiDto
from achievements_analyser.core.account_enums import AccountVisibility
from achievements_analyser.core.sync_enums import ProblemKind, SyncKind, SyncStatus, SyncTrigger


class QueueWorker(ApiDto, frozen=True):
    name: str
    queues: list[str]
    busy: Annotated[int, Meta(description="tasks it runs now")]
    slots: Annotated[int, Meta(description="tasks it can run at once")]


class SteamCalls(ApiDto, frozen=True):
    calls_today: Annotated[int, Meta(description="since midnight UTC")]
    daily_warning: Annotated[int, Meta(description="from the config file; nothing stops there")]
    cooldown_until: Annotated[Optional[datetime], Meta(description="no call to Steam before, e.g. after a 429")]


class EndedSyncCounts(ApiDto, frozen=True):
    ended: int
    with_failed_games: Annotated[int, Meta(description="finished, but some games failed")]
    failed: Annotated[int, Meta(description="failed or aborted; cancelled ones are neither")]


class QueueWorkers(ApiDto, frozen=True):
    workers: Annotated[
        Optional[list[QueueWorker]],
        Meta(description="the workers that answer and take account syncs; null if the queue cannot be reached"),
    ]
    waiting_tasks: Annotated[
        Optional[dict[str, int]], Meta(description="per queue, not yet taken by a worker; null as for workers")
    ]


class QueueOverview(ApiDto, frozen=True):
    steam: Annotated[Optional[SteamCalls], Meta(description="null if the rate limit cannot be read")]
    last_day: Annotated[EndedSyncCounts, Meta(description="syncs that ended in the last 24 hours")]


class TableSize(ApiDto, frozen=True):
    name: str
    total_bytes: Annotated[int, Meta(description="with its indexes")]
    estimated_rows: Annotated[Optional[int], Meta(description="as of the last VACUUM or ANALYZE; null before the first")]


class DatabaseSize(ApiDto, frozen=True):
    total_bytes: Annotated[int, Meta(description="more than the tables together: also the system tables of PostgreSQL")]
    tables: Annotated[list[TableSize], Meta(description="the largest first")]


class SyncAccount(ApiDto, frozen=True):
    account_id: int
    name: str
    visibility: AccountVisibility


class FailedGame(ApiDto, frozen=True):
    app_id: int
    name: Annotated[Optional[str], Meta(description="null for a game that is not in the database")]
    reason: str


class QueueSync(ApiDto, frozen=True):
    """A row of the sync table: an account sync, a single game or all games."""

    sync_id: int
    kind: SyncKind
    status: SyncStatus
    trigger: SyncTrigger
    requested_by: Annotated[Optional[str], Meta(description="username; null for the schedule or a deleted user")]
    account: Annotated[
        Optional[SyncAccount], Meta(description="null for games, and for an account not yet saved or deleted since")
    ]
    external_id: Annotated[Optional[str], Meta(description="as entered: SteamID64 or profile link; only accounts")]
    new_account_name: Annotated[Optional[str], Meta(description="only for an account added by hand")]
    app_id: Annotated[Optional[int], Meta(description="only a single game")]
    game_name: Optional[str]
    created_at: datetime
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    planned: Annotated[int, Meta(description="games of the sync, known once it is planned")]
    done: int
    imported: int
    updated: int
    linked: int
    skipped: int
    hidden: int
    failed: int
    planned_imports: Annotated[int, Meta(description="games to import; one more for each game imported again")]
    imports_done: int
    planned_links: Annotated[int, Meta(description="games to link; one less for each game whose import was skipped or failed")]
    links_done: int
    error: Annotated[Optional[str], Meta(description="why the sync itself failed, was aborted or cancelled")]
    failed_games: list[FailedGame]


class ActiveSyncs(ApiDto, frozen=True):
    running: list[QueueSync]
    waiting: Annotated[
        list[QueueSync],
        Meta(description="in the order they start: single games, then account syncs and all games by hand, then by schedule"),
    ]


class SyncQueued(ApiDto, frozen=True):
    sync_id: int
    sent: Annotated[bool, Meta(description="false: the queue was not reachable, beat starts the sync within 5 minutes")]


class AllGamesEffort(ApiDto, frozen=True):
    """What an import of all games takes."""

    games: Annotated[int, Meta(description="stored games, without skipped apps")]
    seconds: Annotated[int, Meta(description="at least, if the calls to Steam only wait for the rate limit")]


class QueuePlayer(ApiDto, frozen=True):
    account_id: int
    name: str
    external_id: str
    visibility: AccountVisibility
    games: Annotated[int, Meta(description="stored games, also of an account that hides them now")]
    last_fetched_at: Annotated[datetime, Meta(description="last sync that reached Steam, also one that failed later")]
    next_sync_at: Annotated[
        Optional[datetime],
        Meta(description="last finished sync plus interval_hours; null: due at the next run of the schedule"),
    ]


class GameProblem(ApiDto, frozen=True):
    kind: Annotated[ProblemKind, Meta(description="failed: the last import failed; skipped: the import does not store the app")]
    reason: Annotated[str, Meta(description="failed: the error; skipped: a SkipReason")]
    detail: Optional[str] = None


@dataclass(slots=True, frozen=True)
class QueueGameQuery:
    text: Optional[str]  # part of the name, or the whole app id
    problems_only: bool
    achievements_only: bool  # stored games with at least one
    missing_dates_only: bool  # stored games with an achievement without an entered available-since date
    doubtful_dates_only: bool  # stored games with an achievement unlocked before its entered available-since date
    page: int  # from 1
    page_size: int


class QueueGame(ApiDto, frozen=True):
    app_id: int
    name: Annotated[Optional[str], Meta(description="null for an app that was never stored")]
    achievements: Annotated[Optional[int], Meta(description="not archived; of a skipped app as the import saw it")]
    entered_dates: Annotated[
        Optional[int], Meta(description="how many of the achievements have an entered available-since date; null if not stored")
    ]
    doubtful_dates: Annotated[
        Optional[int], Meta(description="how many of the entered dates are after the first unlock of any stored account; null if not stored")
    ]
    fetched_at: Annotated[Optional[datetime], Meta(description="last import or check; null if it never succeeded")]
    problem: Optional[GameProblem]


class QueueGamePage(ApiDto, frozen=True):
    items: list[QueueGame]
    total: Annotated[int, Meta(description="hits over all pages")]
    page: int
    page_size: int
    all_games: Annotated[int, Meta(description="without search and filter")]
    with_problems: Annotated[int, Meta(description="without search")]
    with_achievements: Annotated[int, Meta(description="stored games with at least one not archived; without search")]
    with_missing_dates: Annotated[int, Meta(description="those of them whose dates are not all entered; without search")]
    with_doubtful_dates: Annotated[int, Meta(description="games with doubtful_dates; without search")]


class HiddenData(ApiDto, frozen=True):
    account_id: int
    name: str
    visibility: AccountVisibility
    hidden_since: Annotated[Optional[datetime], Meta(description="null if the account was never seen showing its games")]
    unlocks: Annotated[int, Meta(description="stored unlocks nobody is shown")]
    visibility_checked_at: Optional[datetime]


class OrphanGame(ApiDto, frozen=True):
    app_id: int
    name: Optional[str]
    name_english: Optional[str]
    header_url: Optional[str]
    achievements: Annotated[int, Meta(description="not archived")]
    fetched_at: Annotated[datetime, Meta(description="last import")]
    hidden_owners: Annotated[int, Meta(description="accounts that own it but hide their games; 0: no stored account owns it, e.g. its owners were deleted")]
    hidden_owner_ids: Annotated[Optional[list[int]], Meta(description="these accounts, all in `accounts`; null unless admin")]


class HiddenDataOverview(ApiDto, frozen=True):
    accounts: list[HiddenData]
    orphans: Annotated[list[OrphanGame], Meta(description="stored games that no account showing its games owns")]


class TiedGroup(ApiDto, frozen=True):
    group_id: int
    name: str
    members: Annotated[int, Meta(description="with the account")]


class AccountTies(ApiDto, frozen=True):
    """What goes with an account when it is deleted"""

    account_id: int
    name: str
    games: Annotated[int, Meta(description="stored games it owns")]
    unlocks: int
    groups: Annotated[list[TiedGroup], Meta(description="by name; the account leaves them")]
    linked_by: Annotated[list[str], Meta(description="usernames of the web users who linked the account, by name")]


class OrphansDeleted(ApiDto, frozen=True):
    deleted: Annotated[int, Meta(description="games no account owned")]
