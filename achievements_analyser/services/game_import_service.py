"""Fetches a game's store data and achievements from Steam and saves them to the database."""

import logging
from collections.abc import Sequence
from dataclasses import replace
from enum import StrEnum
from typing import Final

from achievements_analyser.core.game_dto import (
    AchievementText,
    GameSchema,
    GameText,
    SchemaState,
    SkippedApp,
    StoreItem,
)
from achievements_analyser.core.game_enums import Language, SkipReason
from achievements_analyser.core.platform_api import GameDataApi, StoreItemUnavailableError, UnsupportedAppTypeError
from achievements_analyser.core.stores import GameStore, Transactions

logger = logging.getLogger(__name__)


class ImportResult(StrEnum):
    """Outcome of import_game. Every other failure (network, format change) raises PlatformApiError and is worth retrying."""

    IMPORTED = "imported"  # new game, schema changed or full import asked for: everything saved
    UPDATED = "updated"  # schema unchanged: percentages and store data updated (only store data if Steam sent none)
    SKIPPED = "skipped"  # the app is not stored (see SkipReason); noted in skipped_app, retrying makes no sense


class GameImportService:
    # A full import: achievements and store data, each per language
    API_CALLS_PER_LANGUAGE: Final = 2

    def __init__(self, steam: GameDataApi, db: Transactions[GameStore],
        languages: Sequence[Language] = tuple(Language)) -> None:
        if not languages:
            raise ValueError("At least one language is needed")
        self._steam = steam
        self._db = db
        self._languages = tuple(languages)

    def import_game(self, app_id: int, *, full: bool = False) -> ImportResult:
        """Add the game with its store data and all its achievements, or update it if it is already known.

        Shortcut: if the schema (version + hash) is unchanged, only the global percentages change.
        Then the achievements are not fetched in the other languages, which saves one Steam call per extra
        language. The store data is always fetched in every language: names, descriptions and the early
        access state change independently of the achievement schema.
        `full` leaves the shortcut out and saves everything again.
        A game without achievement schema is stored too, with neither sets nor achievements.

        An app without a visible store entry or of a type that is not stored is skipped and noted in skipped_app,
        so the account sync does not try it again on every run. A successful import removes that note.

        Steam is only asked between the transactions: read the stored schema, then write everything at once.
        """
        first_language, *other_languages = self._languages
        # Achievements first, so a skipped app still tells how many achievements it has
        first = self._steam.fetch_game_achievements(app_id, first_language)
        try:
            store_item = self._fetch_store_item(first)
        except StoreItemUnavailableError as error:
            return self._skip(SkippedApp(app_id, SkipReason.STORE_UNAVAILABLE, error.name, len(first.achievements)))
        except UnsupportedAppTypeError as error:
            return self._skip(SkippedApp(app_id, SkipReason.UNSUPPORTED_TYPE, error.type_name, len(first.achievements)))

        with self._db() as store:
            stored_state = store.get_schema_state(app_id)

        unchanged = stored_state == self._state_of(first)
        if unchanged and not full:
            with self._db() as store:
                store.delete_skipped_app(app_id)
                self._update_percentages(store, first, game_fetched=True)
                store.save_store_item(store_item)
            logger.info("Game %s: schema unchanged, updated percentages and store data", app_id)
            return ImportResult.UPDATED

        if first.schema_version is None and stored_state is not None and stored_state.schema_version is not None:
            # Rather a hiccup at Steam than a game losing its achievements. last_fetched_at stays, so the next sync
            # tries again; until then the stored schema is kept.
            logger.warning("Game %s: Steam sent no schema for a game that has one, kept the stored schema", app_id)
            with self._db() as store:
                store.delete_skipped_app(app_id)
                store.save_store_item(store_item)
            return ImportResult.UPDATED

        # Without a schema there are no texts to fetch in the other languages
        remaining_languages = () if first.schema_version is None else other_languages
        schemas = [first, *(self._steam.fetch_game_achievements(app_id, language) for language in remaining_languages)]
        with self._db() as store:
            store.delete_skipped_app(app_id)
            store.save_game(self._merge_languages(schemas), store_item)
        if stored_state is None:
            reason = "new game"
        else:
            reason = "asked for, schema unchanged" if unchanged else "schema changed"
        logger.info("Game %s: full import (%s)", app_id, reason)
        return ImportResult.IMPORTED

    def check_percentages(self, app_id: int) -> bool:
        """Update only the global percentages of a stored game, with a single Steam call.

        False if its schema has changed: then nothing is saved and the game needs an import. The new percentages
        may belong to other sets than the stored ones.
        """
        with self._db() as store:
            # Before asking Steam, so a game that keeps failing does not stay the first in line
            store.note_percentages_check(app_id)
        schema = self._steam.fetch_game_achievements(app_id, self._languages[0])
        with self._db() as store:
            if store.get_schema_state(app_id) != self._state_of(schema):
                return False
            self._update_percentages(store, schema, game_fetched=False)
        return True

    def _fetch_store_item(self, schema: GameSchema) -> StoreItem:
        first_language, *other_languages = self._languages
        dlc_app_ids = {achievement_set.dlc_app_id for achievement_set in schema.sets if achievement_set.dlc_app_id is not None}
        # The dates are the same in every language, so once is enough
        first = self._steam.fetch_store_item(schema.app_id, first_language, sorted(dlc_app_ids))
        return self._merge_store_items([first, *(self._steam.fetch_store_item(schema.app_id, language) for language in other_languages)])

    @staticmethod
    def _state_of(schema: GameSchema) -> SchemaState:
        return SchemaState(schema_version=schema.schema_version, schema_hash=schema.schema_hash)

    @staticmethod
    def _update_percentages(store: GameStore, schema: GameSchema, *, game_fetched: bool) -> None:
        percentages = {achievement.api_name: achievement.global_percent for achievement in schema.achievements}
        display_orders = {achievement.api_name: achievement.display_order for achievement in schema.achievements}
        store.update_percentages(schema.app_id, percentages, display_orders, game_fetched=game_fetched)

    def _skip(self, skipped: SkippedApp) -> ImportResult:
        with self._db() as store:
            store.save_skipped_app(skipped)
        logger.info(
            "Game %s skipped: %s (%s), %d achievements", skipped.app_id, skipped.reason.value, skipped.detail, skipped.achievement_count
        )
        return ImportResult.SKIPPED

    @staticmethod
    def _merge_store_items(items: Sequence[StoreItem]) -> StoreItem:
        """Combine one single-language store item per language. Everything except the texts is taken from the first
        (header included, though a few games have a localized one)."""
        texts: dict[Language, GameText] = {}
        for item in items:
            texts.update(item.texts)
        return replace(items[0], texts=texts)

    @staticmethod
    def _merge_languages(schemas: Sequence[GameSchema]) -> GameSchema:
        """Combine one single-language schema per language into one schema with all texts.

        Everything except the texts is the same in every language, so it is taken from the first schema.
        """
        set_names: dict[int, dict[Language, str]] = {}
        texts: dict[str, dict[Language, AchievementText]] = {}
        for schema in schemas:
            for achievement_set in schema.sets:
                set_names.setdefault(achievement_set.set_id, {}).update(achievement_set.names)
            for achievement in schema.achievements:
                texts.setdefault(achievement.api_name, {}).update(achievement.texts)

        first = schemas[0]
        return replace(
            first,
            sets=tuple(replace(achievement_set, names=set_names[achievement_set.set_id]) for achievement_set in first.sets),
            achievements=tuple(replace(achievement, texts=texts[achievement.api_name]) for achievement in first.achievements),
        )
