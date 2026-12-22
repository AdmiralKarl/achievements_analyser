"""Database models of the syncs: one row per sync, and the games that failed.

The table is also a queue: rows wait until the running sync ends, except single games.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from achievements_analyser.core.sync_enums import SyncKind, SyncStatus, SyncTrigger
from achievements_analyser.database.models.orm_base import Base, enum_type


class SyncRun(Base):
    __tablename__ = "sync_run"
    __table_args__ = (
        CheckConstraint(
            "(kind = 'account' AND external_id IS NOT NULL AND app_id IS NULL)"
            " OR (kind = 'game' AND app_id IS NOT NULL AND external_id IS NULL"
            " AND account_id IS NULL AND new_account_name IS NULL)"
            # Every other kind: no target at all
            " OR (kind NOT IN ('account', 'game') AND external_id IS NULL AND account_id IS NULL"
            " AND new_account_name IS NULL AND app_id IS NULL)",
            name="target",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[SyncKind] = mapped_column(
        enum_type(SyncKind, "sync_kind")
    )
    # Set once the account is in the database; kept as NULL if it is deleted later, external_id still tells which
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("player_account.id", ondelete="SET NULL"), index=True)
    external_id: Mapped[Optional[str]]
    # Only for an account that is not in the database yet
    new_account_name: Mapped[Optional[str]]
    app_id: Mapped[Optional[int]]
    status: Mapped[SyncStatus] = mapped_column(
        enum_type(SyncStatus, "sync_status")
    )
    trigger: Mapped[SyncTrigger] = mapped_column(
        enum_type(SyncTrigger, "sync_trigger")
    )
    # NULL for beat, and for a web user deleted later; trigger tells the two apart
    requested_by: Mapped[Optional[int]] = mapped_column(ForeignKey("web_user.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Set by every task of a running sync when it ends; a sync without progress for too long is aborted
    last_progress_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Games of the sync; each game task adds to done and to the counter of its outcome when it ends
    planned: Mapped[int] = mapped_column(server_default="0")
    done: Mapped[int] = mapped_column(server_default="0")
    imported: Mapped[int] = mapped_column(server_default="0")
    updated: Mapped[int] = mapped_column(server_default="0")
    linked: Mapped[int] = mapped_column(server_default="0")
    skipped: Mapped[int] = mapped_column(server_default="0")
    hidden: Mapped[int] = mapped_column(server_default="0")
    failed: Mapped[int] = mapped_column(server_default="0")
    # The two steps of the games, for the progress bars. A reimport adds to planned_imports, a dropped link
    # (its import was skipped or failed) takes one off planned_links.
    planned_imports: Mapped[int] = mapped_column(server_default="0")
    imports_done: Mapped[int] = mapped_column(server_default="0")
    planned_links: Mapped[int] = mapped_column(server_default="0")
    links_done: Mapped[int] = mapped_column(server_default="0")
    # Why the sync failed or was aborted; never contains a secret
    error: Mapped[Optional[str]]
    # Id of the first task of the workflow
    celery_id: Mapped[Optional[str]]


# Defined after the class because they need the columns; they attach themselves to the table.
# Only one sync runs at a time, single games aside: Steam calls are rate limited globally anyway.
# On status, because it is the same in every row of the index; kind would allow one running sync per kind.
# Written out instead of SyncKind.takes_turns: changing the condition needs a migration.
Index(
    "ix_sync_run_one_running",
    SyncRun.status,
    unique=True,
    postgresql_where=(SyncRun.kind != SyncKind.GAME) & (SyncRun.status == SyncStatus.RUNNING),
)
# At most one waiting or running sync per kind without a target
Index(
    "ix_sync_run_one_active_all_games",
    SyncRun.kind,
    unique=True,
    postgresql_where=SyncRun.kind.not_in((SyncKind.ACCOUNT, SyncKind.GAME))
    & SyncRun.status.in_((SyncStatus.WAITING, SyncStatus.RUNNING)),
)
# At most one waiting or running sync per account
Index(
    "ix_sync_run_one_active_per_account",
    SyncRun.external_id,
    unique=True,
    postgresql_where=SyncRun.status.in_((SyncStatus.WAITING, SyncStatus.RUNNING)),
)


class SyncFailedGame(Base):
    __tablename__ = "sync_failed_game"

    sync_id: Mapped[int] = mapped_column(ForeignKey("sync_run.id", ondelete="CASCADE"), primary_key=True)
    app_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    # The last error, or that the time limit was reached; never contains a secret
    reason: Mapped[str]
