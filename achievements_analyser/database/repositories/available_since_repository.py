"""Since when achievements are available (achievement_update, achievement_available_since).

Writes nothing on its own: the caller commits.
"""

from collections.abc import Collection
from typing import Optional

from sqlalchemy import Text, any_, delete, exists, func, literal, select, update
from sqlalchemy.dialects.postgresql import ARRAY, insert
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.game_available_since_dto import (
    DatedAchievement,
    DatedSet,
    GameAvailableSince,
    GameUpdate,
)
from achievements_analyser.core.available_since_dto import UpdateValues
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.available_since_models import AchievementAvailableSince, AchievementUpdate
from achievements_analyser.database.models.game_models import Achievement, AchievementSet, Game
from achievements_analyser.database.queries.achievement_dates import (
    achievement_date_columns,
    available_since_sources,
    utc_day,
)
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
        achievements = self._achievements(app_id, language)
        used = {achievement.set_id for achievement in achievements}
        return GameAvailableSince(
            app_id=app_id,
            name=game.name,
            game_release=utc_day(game.release),
            sets=[achievement_set for achievement_set in sets if achievement_set.set_id in used],
            updates=self._updates(app_id),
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
        return [DatedSet(set_id, name, dlc_app_id, utc_day(released)) for set_id, name, dlc_app_id, released in rows]

    def _updates(self, app_id: int) -> list[GameUpdate]:
        rows = self._session.execute(
            select(AchievementUpdate.id, AchievementUpdate.available_since, AchievementUpdate.name, AchievementUpdate.source)
            .where(AchievementUpdate.app_id == app_id)
            .order_by(AchievementUpdate.available_since.desc(), AchievementUpdate.id.desc())
        ).all()
        return [GameUpdate(*row) for row in rows]

    def _achievements(self, app_id: int, language: Language) -> list[DatedAchievement]:
        rows = self._session.execute(
            achievement_date_columns([app_id])
            .add_columns(
                achievement_name(Achievement.app_id.expression, Achievement.api_name.expression, language).label("name"),
                achievement_description(Achievement.app_id.expression, Achievement.api_name.expression, language).label("description"),
                Achievement.icon_url,
                Achievement.set_id,
                AchievementUpdate.id.label("update_id"),
            )
            .order_by(Achievement.display_order.asc().nulls_last(), Achievement.api_name)
        ).all()
        return [
            DatedAchievement.of_sources(
                api_name=row.api_name,
                name=row.name,
                description=row.description,
                icon_url=row.icon_url,
                set_id=row.set_id,
                update_id=row.update_id,
                sources=available_since_sources(row),
            )
            for row in rows
        ]
