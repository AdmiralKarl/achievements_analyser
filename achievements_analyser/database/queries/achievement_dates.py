"""What is known about since when achievements are available, for the read-only repositories."""

from collections.abc import Collection
from datetime import UTC, date, datetime
from typing import Any, Optional

from sqlalchemy import ColumnElement, Integer, Row, Select, and_, any_, case, func, literal, select
from sqlalchemy.dialects.postgresql import ARRAY

from achievements_analyser.core.available_since_dto import AvailableSinceSources
from achievements_analyser.database.models.account_models import UnlockedAchievement
from achievements_analyser.database.models.available_since_models import AchievementAvailableSince, AchievementUpdate
from achievements_analyser.database.models.game_models import Achievement, AchievementSet, Game


def achievement_date_columns(app_ids: Collection[int]) -> Select[*tuple[Any, ...]]:
    """Everything available_since_sources() needs, one row per not archived achievement of these games.

    Achievement is joined with its game, its set and, if there is one, its AchievementUpdate; the caller can add columns
    of these.
    """
    wanted = any_(literal(list(app_ids), ARRAY(Integer)))
    # Of all accounts, private ones too: they show as well that the achievement existed
    first_unlocks = (
        select(
            UnlockedAchievement.app_id,
            UnlockedAchievement.api_name,
            func.min(UnlockedAchievement.unlocked_at).label("unlocked_at"),
        )
        .where(UnlockedAchievement.app_id == wanted)
        .group_by(UnlockedAchievement.app_id, UnlockedAchievement.api_name)
        .subquery("first_unlocks")
    )
    # When the first import stored the game's achievements; NULL if that was before first_seen_at existed
    some_unknown: ColumnElement[bool] = func.bool_or(Achievement.first_seen_at.is_(None))
    first_imports = (
        select(Achievement.app_id, case((some_unknown, None), else_=func.min(Achievement.first_seen_at)).label("imported_at"))
        .where(Achievement.app_id == wanted)
        .group_by(Achievement.app_id)
        .subquery("first_imports")
    )
    return (
        select(
            Achievement.app_id,
            Achievement.api_name,
            AchievementUpdate.available_since.label("entered"),
            AchievementSet.dlc_release_date,
            Achievement.first_seen_at,
            first_imports.c.imported_at,
            func.coalesce(Game.original_release_date, Game.release_date).label("game_release_date"),
            first_unlocks.c.unlocked_at.label("first_unlocked_at"),
        )
        .select_from(Achievement)
        .join(Game, Game.app_id == Achievement.app_id)
        .join(AchievementSet, and_(AchievementSet.app_id == Achievement.app_id, AchievementSet.set_id == Achievement.set_id))
        .join(first_imports, first_imports.c.app_id == Achievement.app_id)
        .outerjoin(
            AchievementAvailableSince,
            and_(
                AchievementAvailableSince.app_id == Achievement.app_id,
                AchievementAvailableSince.api_name == Achievement.api_name,
            ),
        )
        .outerjoin(AchievementUpdate, AchievementUpdate.id == AchievementAvailableSince.update_id)
        .outerjoin(
            first_unlocks,
            and_(first_unlocks.c.app_id == Achievement.app_id, first_unlocks.c.api_name == Achievement.api_name),
        )
        .where(Achievement.app_id == wanted, Achievement.archived.is_(False))
    )


def available_since_sources(row: Row[Any]) -> AvailableSinceSources:
    """From a row with the columns of achievement_date_columns()."""
    came_later = row.first_seen_at is not None and (row.imported_at is None or row.first_seen_at > row.imported_at)
    return AvailableSinceSources(
        entered=row.entered,
        dlc_release=utc_day(row.dlc_release_date),
        first_seen=utc_day(row.first_seen_at) if came_later else None,
        game_release=utc_day(row.game_release_date),
        first_unlock=utc_day(row.first_unlocked_at),
    )


def utc_day(moment: Optional[datetime]) -> Optional[date]:
    # The database session may show the time in another zone
    return None if moment is None else moment.astimezone(UTC).date()
