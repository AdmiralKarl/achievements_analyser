"""Database access for games and their achievements."""

import logging
from collections.abc import Collection, Mapping
from typing import Any, Optional

from sqlalchemy import (
    Double,
    Integer,
    SmallInteger,
    Text,
    any_,
    cast,
    column,
    delete,
    func,
    insert,
    literal,
    or_,
    select,
    true,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session, selectinload

from achievements_analyser.core.game_dto import (
    AchievementSchema,
    AchievementSetSchema,
    AchievementText,
    GameSchema,
    SchemaState,
    SkippedApp,
    StoreItem,
)
from achievements_analyser.core.game_enums import Language
from achievements_analyser.core.stores import GameNotFoundError
from achievements_analyser.database.models.game_models import (
    Achievement,
    AchievementPercentHistory,
    AchievementSet,
    AchievementSetTranslation,
    AchievementTranslation,
    Game,
    GameTranslation,
    SkippedAppRow,
)

logger = logging.getLogger(__name__)


class GameRepository:
    """Saves a game's store data and achievement schema: new rows are created complete, existing rows are updated in place.

    Nothing is deleted: achievements or sets that Steam no longer returns stay as they are,
    because unlocks of players will reference them. Steam marks removed ones as archived.
    Committing is up to the caller, so several operations can share one transaction.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_schema_state(self, app_id: int) -> Optional[SchemaState]:
        row = self._session.execute(select(Game.schema_version, Game.schema_hash).where(Game.app_id == app_id)).one_or_none()
        return None if row is None else SchemaState(schema_version=row.schema_version, schema_hash=row.schema_hash)

    def save_game(self, schema: GameSchema, store_item: StoreItem) -> None:
        if schema.app_id != store_item.app_id:
            raise ValueError(f"Schema of app {schema.app_id} and store item of app {store_item.app_id} do not match")
        game = self._load_game(schema.app_id)
        if game is None:
            # last_fetched_at comes from the server_default; the rest is filled in by _apply_store_item
            game = Game(app_id=schema.app_id, schema_version=schema.schema_version, schema_hash=schema.schema_hash)
            self._session.add(game)
        else:
            self._assign(game, schema_version=schema.schema_version, schema_hash=schema.schema_hash)
            # Always, also when nothing else changed: the game was fetched now. The database evaluates now().
            game.last_fetched_at = func.now()
        game.percentages_checked_at = func.now()
        self._apply_store_item(game, store_item)

        # Sets first: when an old game gets sets retrofitted, achievements move into sets that are new
        sets_by_id = self._save_sets(game, schema)
        self._apply_dlc_release_dates(game, store_item)
        self._save_achievements(sets_by_id, schema.achievements)
        self._session.flush()
        self._record_percentages(schema.app_id, [achievement.api_name for achievement in schema.achievements])

    def save_store_item(self, store_item: StoreItem) -> None:
        game = self._session.get(Game, store_item.app_id)
        if game is None:
            raise GameNotFoundError(f"Game {store_item.app_id} is not in the database")
        self._apply_store_item(game, store_item)
        if store_item.dlc_release_dates:
            self._apply_dlc_release_dates(game, store_item)
        self._session.flush()

    def note_percentages_check(self, app_id: int) -> None:
        self._session.execute(update(Game).where(Game.app_id == app_id).values(percentages_checked_at=func.now()))

    def update_percentages(
        self, app_id: int, percentages: Mapping[str, float], display_orders: Mapping[str, int], *, game_fetched: bool
    ) -> None:
        times: dict[str, Any] = {"percentages_checked_at": func.now()}
        if game_fetched:
            times["last_fetched_at"] = func.now()
        updated = self._session.scalar(update(Game).where(Game.app_id == app_id).values(times).returning(Game.app_id))
        if updated is None:
            raise GameNotFoundError(f"Game {app_id} is not in the database")

        stored = frozenset(self._session.scalars(select(Achievement.api_name).where(Achievement.app_id == app_id)))
        # With an unchanged schema Steam returns exactly the stored achievements; anything else is worth noticing
        unknown = percentages.keys() - stored
        if unknown:
            logger.warning("Game %s: percentages for achievements not in the database: %s", app_id, sorted(unknown))

        names = sorted(percentages.keys() & display_orders.keys() & stored)
        # Three arrays instead of a parameter per value: a game can have thousands of achievements
        sent = (
            func.unnest(
                literal(names, ARRAY(Text)),
                literal([percentages[name] for name in names], ARRAY(Double)),
                literal([display_orders[name] for name in names], ARRAY(Integer)),
            )
            .table_valued(column("api_name", Text), column("global_percent", Double), column("display_order", Integer))
            .render_derived()
        )
        self._session.execute(
            update(Achievement)
            .where(
                Achievement.app_id == app_id,
                Achievement.api_name == sent.c.api_name,
                # Unchanged rows stay untouched
                or_(
                    Achievement.global_percent.is_distinct_from(sent.c.global_percent),
                    Achievement.display_order.is_distinct_from(sent.c.display_order),
                ),
            )
            .values(global_percent=sent.c.global_percent, display_order=sent.c.display_order)
        )
        self._record_percentages(app_id, names)

    def save_skipped_app(self, skipped: SkippedApp) -> None:
        row = self._session.get(SkippedAppRow, skipped.app_id)
        if row is None:
            # checked_at comes from the server_default
            row = SkippedAppRow(app_id=skipped.app_id)
            self._session.add(row)
        else:
            row.checked_at = func.now()
        self._assign(row, reason=skipped.reason, detail=skipped.detail, achievement_count=skipped.achievement_count)
        self._session.flush()

    def delete_skipped_app(self, app_id: int) -> None:
        self._session.execute(delete(SkippedAppRow).where(SkippedAppRow.app_id == app_id))

    def _record_percentages(self, app_id: int, api_names: Collection[str]) -> None:
        """Bring the history in line with the stored percentages and sets of these achievements, the ones Steam sent.

        Must follow every write of global_percent, in the same transaction.
        """
        if not api_names:
            return
        history = AchievementPercentHistory
        sent = (Achievement.app_id == app_id, Achievement.api_name == any_(literal(list(api_names), ARRAY(Text))))
        of_achievement = (history.app_id == Achievement.app_id, history.api_name == Achievement.api_name)

        # One index lookup per achievement; the other rows of a long history are not read
        newest = (
            select(history.set_id, history.percent_tenths)
            .where(*of_achievement)
            .order_by(history.first_seen_at.desc())
            .limit(1)
            .lateral("newest")
        )
        percent_tenths = cast(func.round(Achievement.global_percent * 10), SmallInteger)
        self._session.execute(
            insert(history).from_select(
                ["app_id", "api_name", "set_id", "percent_tenths"],
                select(Achievement.app_id, Achievement.api_name, Achievement.set_id, percent_tenths)
                .outerjoin(newest, true())
                .where(
                    *sent,
                    or_(
                        newest.c.percent_tenths.is_distinct_from(percent_tenths),
                        newest.c.set_id.is_distinct_from(Achievement.set_id),
                    ),
                ),
            )
        )

        newest_start = select(func.max(history.first_seen_at)).where(*of_achievement).correlate(Achievement).scalar_subquery()
        confirmed = select(Achievement.api_name, newest_start.label("first_seen_at")).where(*sent).subquery("confirmed")
        self._session.execute(
            update(history)
            .where(
                history.app_id == app_id,
                history.api_name == confirmed.c.api_name,
                history.first_seen_at == confirmed.c.first_seen_at,
                # Leaves out the rows just inserted
                history.last_seen_at < func.now(),
            )
            .values(last_seen_at=func.now())
            .execution_options(synchronize_session=False)
        )

    def _load_game(self, app_id: int) -> Optional[Game]:
        # The whole game in a few queries instead of one per set / achievement / translation
        sets = selectinload(Game.sets)
        return self._session.get(
            Game,
            app_id,
            options=[
                selectinload(Game.translations),
                sets.selectinload(AchievementSet.translations),
                sets.selectinload(AchievementSet.achievements).selectinload(Achievement.translations),
            ],
        )

    @classmethod
    def _apply_store_item(cls, game: Game, item: StoreItem) -> None:
        """Works for a new game too: its attributes are still None, so _assign sets every one of them."""
        cls._assign(
            game,
            app_type=item.app_type,
            release_date=item.release_date,
            original_release_date=item.original_release_date,
            is_early_access=item.is_early_access,
            header_url=item.header_url,
        )
        by_language = {translation.language: translation for translation in game.translations}
        for language, text in item.texts.items():
            translation = by_language.get(language)
            if translation is None:
                game.translations.append(
                    GameTranslation(language=language, name=text.name, short_description=text.short_description)
                )
            else:
                cls._assign(translation, name=text.name, short_description=text.short_description)

    @classmethod
    def _apply_dlc_release_dates(cls, game: Game, item: StoreItem) -> None:
        """A DLC without a date keeps the stored one: the store forgets DLCs that are no longer sold."""
        for achievement_set in game.sets:
            release_date = item.dlc_release_dates.get(achievement_set.dlc_app_id) if achievement_set.dlc_app_id else None
            if release_date is not None:
                cls._assign(achievement_set, dlc_release_date=release_date)

    @classmethod
    def _save_sets(cls, game: Game, schema: GameSchema) -> dict[int, AchievementSet]:
        """Create missing sets and update existing ones. Returns all sets of the game by id."""
        sets_by_id = {achievement_set.set_id: achievement_set for achievement_set in game.sets}
        for set_schema in schema.sets:
            existing = sets_by_id.get(set_schema.set_id)
            if existing is None:
                new_set = sets_by_id[set_schema.set_id] = cls._new_set(set_schema)
                game.sets.append(new_set)
            else:
                cls._update_set(existing, set_schema)
        return sets_by_id

    @classmethod
    def _save_achievements(cls, sets_by_id: Mapping[int, AchievementSet], schemas: tuple[AchievementSchema, ...]) -> None:
        existing = {achievement.api_name: achievement for achievement_set in sets_by_id.values() for achievement in achievement_set.achievements}
        for schema in schemas:
            target_set = sets_by_id[schema.set_id]
            achievement = existing.get(schema.api_name)
            if achievement is None:
                target_set.achievements.append(cls._new_achievement(schema))
                continue

            if achievement.achievement_set is not target_set:
                # Only the reference changes (an UPDATE of set_id); translations stay untouched
                achievement.achievement_set = target_set
            cls._update_achievement(achievement, schema)

    @staticmethod
    def _new_set(schema: AchievementSetSchema) -> AchievementSet:
        return AchievementSet(
            set_id=schema.set_id,
            dlc_app_id=schema.dlc_app_id,
            display_order=schema.display_order,
            archived=schema.archived,
            translations=[AchievementSetTranslation(language=language, name=name) for language, name in schema.names.items()],
        )

    @staticmethod
    def _new_achievement(schema: AchievementSchema) -> Achievement:
        return Achievement(
            api_name=schema.api_name,
            hidden=schema.hidden,
            archived=schema.archived,
            icon_url=schema.icon_url,
            icon_gray_url=schema.icon_gray_url,
            global_percent=schema.global_percent,
            display_order=schema.display_order,
            internal_key=schema.internal_key,
            first_seen_at=func.now(),
            translations=[
                AchievementTranslation(language=language, display_name=text.display_name, description=text.description)
                for language, text in schema.texts.items()
            ],
        )

    @classmethod
    def _update_set(cls, achievement_set: AchievementSet, schema: AchievementSetSchema) -> None:
        cls._assign(achievement_set, dlc_app_id=schema.dlc_app_id, display_order=schema.display_order, archived=schema.archived)
        by_language = {translation.language: translation for translation in achievement_set.translations}
        for language, name in schema.names.items():
            translation = by_language.get(language)
            if translation is None:
                achievement_set.translations.append(AchievementSetTranslation(language=language, name=name))
            else:
                cls._assign(translation, name=name)

    @classmethod
    def _update_achievement(cls, achievement: Achievement, schema: AchievementSchema) -> None:
        cls._assign(
            achievement,
            hidden=schema.hidden,
            archived=schema.archived,
            icon_url=schema.icon_url,
            icon_gray_url=schema.icon_gray_url,
            global_percent=schema.global_percent,
            display_order=schema.display_order,
            internal_key=schema.internal_key,
        )
        cls._update_texts(achievement, schema.texts)

    @classmethod
    def _update_texts(cls, achievement: Achievement, texts: Mapping[Language, AchievementText]) -> None:
        by_language = {translation.language: translation for translation in achievement.translations}
        for language, text in texts.items():
            translation = by_language.get(language)
            if translation is None:
                achievement.translations.append(
                    AchievementTranslation(language=language, display_name=text.display_name, description=text.description)
                )
            else:
                cls._assign(translation, display_name=text.display_name, description=text.description)

    @staticmethod
    def _assign(row: Any, **values: Any) -> None:
        """Set only attributes whose value differs, so unchanged rows stay untouched."""
        for name, value in values.items():
            if getattr(row, name) != value:
                setattr(row, name, value)
