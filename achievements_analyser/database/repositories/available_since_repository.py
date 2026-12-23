"""Since when achievements are available (achievement_update, achievement_available_since).

Writes nothing on its own: the caller commits.
"""

from collections.abc import Collection
from datetime import UTC, date, datetime
from typing import Optional

from sqlalchemy import Text, and_, any_, delete, exists, func, literal, select, update
from sqlalchemy.dialects.postgresql import ARRAY, insert
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.game_available_since_dto import (
    DatedAchievement,
    DatedSet,
    GameAvailableSince,
    GameUpdate,
)
from achievements_analyser.core.available_since_dto import AvailableSinceSources, UpdateValues
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import UnlockedAchievement
from achievements_analyser.database.models.available_since_models import AchievementAvailableSince, AchievementUpdate
from achievements_analyser.database.models.game_models import Achievement, AchievementSet, Game
from achievements_analyser.database.queries.translated_names import (
    achievement_description,
    achievement_name,
    game_name,
    set_name,
)


class AvailableSinceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def game(self, app_id: int, language: Language) -> Optional[GameAvailableSince]:
        """The game with its achievements and all that is known about their dates; None if there is no such game."""
        game = self._session.execute(
            select(
                game_name(Game.app_id.expression, language).label("name"),
                func.coalesce(Game.original_release_date, Game.release_date).label("release"),
            ).where(Game.app_id == app_id)
        ).one_or_none()
        if game is None:
            return None
        sets = self._sets(app_id, language)
        updates = self._updates(app_id)
        achievements = self._achievements(app_id, language, self._day(game.release), sets, updates)
        used = {achievement.set_id for achievement in achievements}
        return GameAvailableSince(
            app_id=app_id,
            name=game.name,
            game_release=self._day(game.release),
            sets=[achievement_set for achievement_set in sets if achievement_set.set_id in used],
            updates=updates,
            achievements=achievements,
        )

    def lock_game(self, app_id: int) -> bool:
        # Not the plain FOR UPDATE: it would also block an account sync that links the game
        locked = select(Game.app_id).where(Game.app_id == app_id).with_for_update(key_share=True)
        return self._session.scalar(locked) is not None

    def known_achievements(self, app_id: int, api_names: Collection[str]) -> frozenset[str]:
        return frozenset(
            self._session.scalars(
                select(Achievement.api_name).where(
                    Achievement.app_id == app_id,
                    Achievement.archived.is_(False),
                    Achievement.api_name == any_(literal(list(api_names), ARRAY(Text))),
                )
            )
        )

    def find_update(self, app_id: int, values: UpdateValues) -> Optional[int]:
        return self._session.scalar(
            select(AchievementUpdate.id).where(
                AchievementUpdate.app_id == app_id,
                AchievementUpdate.available_since == values.available_since,
                AchievementUpdate.name.is_not_distinct_from(values.name),
                AchievementUpdate.source.is_not_distinct_from(values.source),
            )
        )

    def has_update(self, app_id: int, update_id: int) -> bool:
        found = select(exists().where(AchievementUpdate.app_id == app_id, AchievementUpdate.id == update_id))
        return self._session.scalar(found) or False

    def add_update(self, app_id: int, values: UpdateValues, entered_by: int) -> int:
        return self._session.scalars(
            insert(AchievementUpdate)
            .values(
                app_id=app_id,
                available_since=values.available_since,
                name=values.name,
                source=values.source,
                entered_by=entered_by,
            )
            .returning(AchievementUpdate.id)
        ).one()

    def change_update(self, update_id: int, values: UpdateValues, entered_by: int) -> None:
        self._session.execute(
            update(AchievementUpdate)
            .where(AchievementUpdate.id == update_id)
            .values(
                available_since=values.available_since,
                name=values.name,
                source=values.source,
                entered_by=entered_by,
                entered_at=func.now(),
            )
        )

    def assign(self, app_id: int, update_id: int, api_names: Collection[str]) -> None:
        values = insert(AchievementAvailableSince).values(
            [{"app_id": app_id, "api_name": api_name, "update_id": update_id} for api_name in api_names]
        )
        self._session.execute(
            values.on_conflict_do_update(
                index_elements=[AchievementAvailableSince.app_id, AchievementAvailableSince.api_name],
                set_={AchievementAvailableSince.update_id: values.excluded.update_id},
            )
        )

    def move_achievements(self, app_id: int, from_update: int, to_update: int) -> None:
        self._session.execute(
            update(AchievementAvailableSince)
            .where(AchievementAvailableSince.app_id == app_id, AchievementAvailableSince.update_id == from_update)
            .values(update_id=to_update)
        )

    def unassign(self, app_id: int, api_names: Collection[str]) -> None:
        self._session.execute(
            delete(AchievementAvailableSince).where(
                AchievementAvailableSince.app_id == app_id,
                AchievementAvailableSince.api_name == any_(literal(list(api_names), ARRAY(Text))),
            )
        )

    def delete_update(self, update_id: int) -> None:
        # The rows of its achievements go with it (ON DELETE CASCADE)
        self._session.execute(delete(AchievementUpdate).where(AchievementUpdate.id == update_id))

    def delete_empty_updates(self, app_id: int) -> None:
        used = exists().where(
            AchievementAvailableSince.app_id == AchievementUpdate.app_id, AchievementAvailableSince.update_id == AchievementUpdate.id
        )
        self._session.execute(
            delete(AchievementUpdate)
            .where(AchievementUpdate.app_id == app_id, ~used)
            .execution_options(synchronize_session=False)
        )

    def _sets(self, app_id: int, language: Language) -> list[DatedSet]:
        rows = self._session.execute(
            select(
                AchievementSet.set_id,
                set_name(AchievementSet.app_id.expression, AchievementSet.set_id.expression, language),
                AchievementSet.dlc_app_id,
                AchievementSet.dlc_release_date,
            )
            .where(AchievementSet.app_id == app_id)
            .order_by(AchievementSet.display_order, AchievementSet.set_id)
        ).all()
        return [DatedSet(set_id, name, dlc_app_id, self._day(released)) for set_id, name, dlc_app_id, released in rows]

    def _updates(self, app_id: int) -> list[GameUpdate]:
        rows = self._session.execute(
            select(AchievementUpdate.id, AchievementUpdate.available_since, AchievementUpdate.name, AchievementUpdate.source)
            .where(AchievementUpdate.app_id == app_id)
            .order_by(AchievementUpdate.available_since.desc(), AchievementUpdate.id.desc())
        ).all()
        return [GameUpdate(*row) for row in rows]

    def _achievements(
        self, app_id: int, language: Language, game_release: Optional[date], sets: list[DatedSet], updates: list[GameUpdate]
    ) -> list[DatedAchievement]:
        first_unlocks = (
            select(UnlockedAchievement.api_name, func.min(UnlockedAchievement.unlocked_at).label("unlocked_at"))
            .where(UnlockedAchievement.app_id == app_id)
            .group_by(UnlockedAchievement.api_name)
            .subquery("first_unlocks")
        )
        rows = self._session.execute(
            select(
                Achievement.api_name,
                achievement_name(Achievement.app_id.expression, Achievement.api_name.expression, language).label("name"),
                achievement_description(Achievement.app_id.expression, Achievement.api_name.expression, language).label("description"),
                Achievement.icon_url,
                Achievement.set_id,
                Achievement.first_seen_at,
                AchievementAvailableSince.update_id,
                first_unlocks.c.unlocked_at,
            )
            .outerjoin(
                AchievementAvailableSince,
                and_(
                    AchievementAvailableSince.app_id == Achievement.app_id,
                    AchievementAvailableSince.api_name == Achievement.api_name,
                ),
            )
            .outerjoin(first_unlocks, first_unlocks.c.api_name == Achievement.api_name)
            .where(Achievement.app_id == app_id, Achievement.archived.is_(False))
            .order_by(Achievement.display_order.asc().nulls_last(), Achievement.api_name)
        ).all()
        dlc_releases = {achievement_set.set_id: achievement_set.dlc_release for achievement_set in sets}
        entered = {game_update.update_id: game_update.available_since for game_update in updates}
        game_first_seen_at = self._game_first_seen_at(app_id)
        return [
            DatedAchievement.of_sources(
                api_name=row.api_name,
                name=row.name,
                description=row.description,
                icon_url=row.icon_url,
                set_id=row.set_id,
                update_id=row.update_id,
                sources=AvailableSinceSources(
                    entered=entered.get(row.update_id),
                    dlc_release=dlc_releases[row.set_id],
                    first_seen=self._first_seen(row.first_seen_at, game_first_seen_at),
                    game_release=game_release,
                    first_unlock=self._day(row.unlocked_at),
                ),
            )
            for row in rows
        ]

    def _game_first_seen_at(self, app_id: int) -> Optional[datetime]:
        """When the first import stored the game's achievements; None if that was before first_seen_at existed."""
        some_unknown, earliest = self._session.execute(
            select(func.bool_or(Achievement.first_seen_at.is_(None)), func.min(Achievement.first_seen_at)).where(
                Achievement.app_id == app_id
            )
        ).one()
        return None if some_unknown else earliest

    @classmethod
    def _first_seen(cls, seen_at: Optional[datetime], game_seen_at: Optional[datetime]) -> Optional[date]:
        came_later = seen_at is not None and (game_seen_at is None or seen_at > game_seen_at)
        return cls._day(seen_at) if came_later else None

    @staticmethod
    def _day(moment: Optional[datetime]) -> Optional[date]:
        return None if moment is None else moment.astimezone(UTC).date()
