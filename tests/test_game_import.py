"""GameImportService with fakes for Steam and the database (no Docker needed)."""

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Optional

import pytest

from achievements_analyser.game_dto import (
    AchievementSchema,
    AchievementSetSchema,
    AchievementText,
    GameSchema,
    GameText,
    SchemaState,
    StoreItem,
)
from achievements_analyser.game_enums import AppType, Language
from achievements_analyser.game_import import GameImportService

NAMES = {
    Language.ENGLISH: ("Northern Lords", "Far from Home", "Have your capital on an island"),
    Language.GERMAN: ("Nordmänner", "Fern der Heimat", "Habe deine Hauptstadt auf einer Insel"),
}
GAME_TEXTS = {
    Language.ENGLISH: GameText("Crusader Kings III", "Paradox Development Studio brings you the sequel"),
    Language.GERMAN: GameText("Crusader Kings III", "Paradox Development Studio präsentiert die Fortsetzung"),
}


def _response(language: Language) -> GameSchema:
    """What the Steam client returns: texts in one language only."""
    set_name, display_name, description = NAMES[language]
    return GameSchema(
        app_id=1158310,
        schema_version=34,
        schema_hash=123,
        sets=(
            AchievementSetSchema(set_id=0, dlc_app_id=None, display_order=0, archived=False, names={language: ""}),
            AchievementSetSchema(set_id=1, dlc_app_id=1303183, display_order=0, archived=False, names={language: set_name}),
        ),
        achievements=(
            AchievementSchema(
                api_name="fp1_01_achievement",
                set_id=1,
                hidden=False,
                archived=False,
                icon_url="a.jpg",
                icon_gray_url="a_gray.jpg",
                global_percent=4.2,
                texts={language: AchievementText(display_name, description)},
            ),
        ),
    )


def _store_response(language: Language) -> StoreItem:
    return StoreItem(
        app_id=1158310,
        app_type=AppType.GAME,
        release_date=datetime(2020, 9, 1, tzinfo=UTC),
        original_release_date=None,
        is_early_access=False,
        texts={language: GAME_TEXTS[language]},
    )


class FakeSteam:
    def __init__(self) -> None:
        self.requested: list[tuple[int, Language]] = []
        self.store_requested: list[tuple[int, Language]] = []

    def fetch_game_achievements(self, app_id: int, language: Language) -> GameSchema:
        self.requested.append((app_id, language))
        return _response(language)

    def fetch_store_item(self, app_id: int, language: Language) -> StoreItem:
        self.store_requested.append((app_id, language))
        return _store_response(language)


class FakeStore:
    def __init__(self, state: Optional[SchemaState] = None) -> None:
        self.state = state
        self.saved: list[tuple[GameSchema, StoreItem]] = []
        self.store_items: list[StoreItem] = []
        self.percentages: list[tuple[int, Mapping[str, float]]] = []

    def get_schema_state(self, app_id: int) -> Optional[SchemaState]:
        return self.state

    def save_game(self, schema: GameSchema, store_item: StoreItem) -> None:
        self.saved.append((schema, store_item))

    def save_store_item(self, store_item: StoreItem) -> None:
        self.store_items.append(store_item)

    def update_percentages(self, app_id: int, percentages: Mapping[str, float]) -> None:
        self.percentages.append((app_id, percentages))


def test_new_game_fetches_every_language_and_merges_texts():
    steam, store = FakeSteam(), FakeStore(state=None)

    GameImportService(steam, store).import_game(1158310)

    assert steam.requested == [(1158310, language) for language in Language]
    assert steam.store_requested == [(1158310, language) for language in Language]
    [(schema, store_item)] = store.saved
    assert store_item.texts == GAME_TEXTS
    assert (store_item.app_type, store_item.release_date) == (AppType.GAME, datetime(2020, 9, 1, tzinfo=UTC))
    assert (schema.app_id, schema.schema_version, schema.schema_hash) == (1158310, 34, 123)

    base_set, dlc_set = schema.sets
    assert base_set.names == {Language.ENGLISH: "", Language.GERMAN: ""}
    assert dlc_set.names == {Language.ENGLISH: "Northern Lords", Language.GERMAN: "Nordmänner"}

    [achievement] = schema.achievements
    assert achievement.set_id == 1
    assert achievement.texts == {
        Language.ENGLISH: AchievementText("Far from Home", "Have your capital on an island"),
        Language.GERMAN: AchievementText("Fern der Heimat", "Habe deine Hauptstadt auf einer Insel"),
    }


def test_unchanged_schema_fetches_one_language_and_updates_percentages_and_store_data():
    steam, store = FakeSteam(), FakeStore(state=SchemaState(schema_version=34, schema_hash=123))

    GameImportService(steam, store).import_game(1158310)

    assert steam.requested == [(1158310, Language.ENGLISH)]
    assert store.percentages == [(1158310, {"fp1_01_achievement": 4.2})]
    assert store.saved == []
    # Store texts can change without a schema change, so they are fetched in every language anyway
    assert steam.store_requested == [(1158310, language) for language in Language]
    [store_item] = store.store_items
    assert store_item.texts == GAME_TEXTS


@pytest.mark.parametrize("stored", [SchemaState(schema_version=33, schema_hash=123), SchemaState(schema_version=34, schema_hash=999)])
def test_changed_schema_does_a_full_import(stored: SchemaState):
    steam, store = FakeSteam(), FakeStore(state=stored)

    GameImportService(steam, store).import_game(1158310)

    assert steam.requested == [(1158310, language) for language in Language]
    assert len(store.saved) == 1
    assert store.percentages == []
    assert store.store_items == []


def test_import_needs_a_language():
    with pytest.raises(ValueError):
        GameImportService(FakeSteam(), FakeStore(), languages=())
