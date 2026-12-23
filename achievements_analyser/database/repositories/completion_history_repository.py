"""Read-only: the dates CompletionHistoryService computes with. Implements its CompletionHistoryStore."""

from collections import defaultdict
from collections.abc import Collection, Sequence
from typing import Optional

from sqlalchemy import Select, and_, exists, func, select
from sqlalchemy.orm import Session

from achievements_analyser.core.game_enums import Language
from achievements_analyser.core.unlock_dates_dto import AchievementDates, GameDates, Unlock
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.available_since_models import AchievementUpdate
from achievements_analyser.database.models.game_models import (
    Achievement,
    AchievementPercentHistory,
    AchievementSet,
    Game,
)
from achievements_analyser.database.queries.achievement_dates import (
    achievement_date_columns,
    available_since_sources,
    utc_day,
)
from achievements_analyser.database.queries.listed_achievements import counted_unlocks
from achievements_analyser.database.queries.translated_names import game_name, set_name


class CompletionHistoryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def games(self, account_ids: Collection[int], language: Language, min_owners: int) -> list[GameDates]:
        unlocks = self._unlocks(account_ids, min_owners)
        names = self._names(unlocks.keys(), language)
        achievements = self._achievements(unlocks.keys(), language)
        return [GameDates(app_id, names[app_id], achievements[app_id], unlocks[app_id]) for app_id in sorted(unlocks)]

    def not_counted_games(self, account_ids: Collection[int], min_owners: int) -> int:
        never_fetched = (
            self._owned_games(account_ids, min_owners)
            .where(exists().where(Achievement.app_id == OwnedGame.app_id, Achievement.archived.is_(False)))
            .having(func.count(OwnedGame.achievements_fetched_at) == 0)
            .subquery("never_fetched")
        )
        return self._session.scalars(select(func.count()).select_from(never_fetched)).one()

    @staticmethod
    def _owned_games(account_ids: Collection[int], min_owners: int) -> Select[int]:
        return (
            select(OwnedGame.app_id)
            .where(OwnedGame.account_id.in_(account_ids))
            .group_by(OwnedGame.app_id)
            .having(func.count() >= min_owners)
        )

    def _unlocks(self, account_ids: Collection[int], min_owners: int) -> dict[int, dict[int, dict[str, Unlock]]]:
        """By app id, account and api_name."""
        rows = self._session.execute(
            counted_unlocks(PlayerAccount.id.in_(account_ids))
            .where(UnlockedAchievement.app_id.in_(self._owned_games(account_ids, min_owners)))
            .with_only_columns(
                UnlockedAchievement.app_id,
                UnlockedAchievement.account_id,
                UnlockedAchievement.api_name,
                UnlockedAchievement.unlocked_at,
                OwnedGame.achievements_fetched_at,
            )
        ).all()
        unlocks: defaultdict[int, defaultdict[int, dict[str, Unlock]]] = defaultdict(lambda: defaultdict(dict))
        for app_id, account_id, api_name, unlocked_at, fetched_at in rows:
            unlocks[app_id][account_id][api_name] = Unlock(
                day=utc_day(unlocked_at), undated_by=utc_day(fetched_at) if unlocked_at is None else None
            )
        return {app_id: dict(accounts) for app_id, accounts in unlocks.items()}

    def _names(self, app_ids: Collection[int], language: Language) -> dict[int, Optional[str]]:
        names = select(Game.app_id, game_name(Game.app_id.expression, language)).where(Game.app_id.in_(app_ids))
        return dict(self._session.execute(names).all())

    def _achievements(self, app_ids: Collection[int], language: Language) -> dict[int, Sequence[AchievementDates]]:
        dlc_names = self._dlc_names(app_ids, language)
        first_fetches = (
            select(
                AchievementPercentHistory.app_id,
                AchievementPercentHistory.api_name,
                func.min(AchievementPercentHistory.first_seen_at).label("fetched_at"),
            )
            .where(AchievementPercentHistory.app_id.in_(app_ids))
            .group_by(AchievementPercentHistory.app_id, AchievementPercentHistory.api_name)
            .subquery("first_fetches")
        )
        rows = self._session.execute(
            achievement_date_columns(app_ids)
            .add_columns(
                Achievement.set_id,
                AchievementUpdate.name.label("update_name"),
                # least() skips NULL
                func.least(Achievement.first_seen_at, first_fetches.c.fetched_at).label("observed_at"),
            )
            .outerjoin(
                first_fetches,
                and_(first_fetches.c.app_id == Achievement.app_id, first_fetches.c.api_name == Achievement.api_name),
            )
        ).all()
        achievements: defaultdict[int, list[AchievementDates]] = defaultdict(list)
        for row in rows:
            achievements[row.app_id].append(
                AchievementDates(
                    api_name=row.api_name,
                    sources=available_since_sources(row),
                    observed=utc_day(row.observed_at),
                    added_by=row.update_name or dlc_names.get((row.app_id, row.set_id)),
                )
            )
        return dict(achievements)

    def _dlc_names(self, app_ids: Collection[int], language: Language) -> dict[tuple[int, int], Optional[str]]:
        """By app id and set id."""
        rows = self._session.execute(
            select(
                AchievementSet.app_id,
                AchievementSet.set_id,
                set_name(AchievementSet.app_id.expression, AchievementSet.set_id.expression, language),
            ).where(AchievementSet.app_id.in_(app_ids), AchievementSet.dlc_app_id.is_not(None))
        ).all()
        return {(app_id, set_id): name for app_id, set_id, name in rows}
