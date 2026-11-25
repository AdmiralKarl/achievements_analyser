"""Fetches a game's store data and achievements from Steam and saves them to the database."""

import logging
from collections.abc import Sequence
from dataclasses import replace

from achievements_analyser.crawler.steam_game_client import GameDataApi
from achievements_analyser.database.game_repository import GameStore
from achievements_analyser.game_dto import AchievementText, GameSchema, GameText, SchemaState, StoreItem
from achievements_analyser.game_enums import Language

logger = logging.getLogger(__name__)


class GameImportService:
    def __init__(self, steam: GameDataApi, store: GameStore,
        languages: Sequence[Language] = tuple(Language)) -> None:
        if not languages:
            raise ValueError("At least one language is needed")
        self._steam = steam
        self._store = store
        self._languages = tuple(languages)

    def import_game(self, app_id: int) -> None:
        """Add the game with its store data and all its achievements, or update it if it is already known.

        Shortcut: if the schema (version + hash) is unchanged, only the global percentages change.
        Then the achievements are not fetched in the other languages, which saves one Steam call per extra
        language. The store data is always fetched in every language: names, descriptions and the early
        access state change independently of the achievement schema.
        A game without achievement schema is stored too, with neither sets nor achievements.
        """
        first_language, *other_languages = self._languages
        first = self._steam.fetch_game_achievements(app_id, first_language)
        store_item = self._merge_store_items([self._steam.fetch_store_item(app_id, language) for language in self._languages])

        stored_state = self._store.get_schema_state(app_id)
        if stored_state == SchemaState(schema_version=first.schema_version, schema_hash=first.schema_hash):
            percentages = {achievement.api_name: achievement.global_percent for achievement in first.achievements}
            self._store.update_percentages(app_id, percentages)
            self._store.save_store_item(store_item)
            logger.info("Game %s: schema unchanged, updated percentages and store data", app_id)
        else:
            # Without a schema there are no texts to fetch in the other languages
            remaining_languages = () if first.schema_version is None else other_languages
            schemas = [first, *(self._steam.fetch_game_achievements(app_id, language) for language in remaining_languages)]
            self._store.save_game(self._merge_languages(schemas), store_item)
            logger.info("Game %s: full import (%s)", app_id, "new game" if stored_state is None else "schema changed")

    @staticmethod
    def _merge_store_items(items: Sequence[StoreItem]) -> StoreItem:
        """Combine one single-language store item per language. Everything except the texts is taken from the first."""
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
