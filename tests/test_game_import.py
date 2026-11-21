"""GameImportService with fakes for Steam and the database (no Docker needed)."""

from collections.abc import Mapping
from typing import Optional

import pytest

from achievements_analyser.game_dto import (
    AchievementSchema,
    AchievementSetSchema,
    AchievementText,
    GameSchema,
    SchemaState,
)
from achievements_analyser.game_import import GameImportService
from achievements_analyser.language import Language

NAMES = {
    Language.ENGLISH: ("Northern Lords", "Far from Home", "Have your capital on an island"),
    Language.GERMAN: ("Nordmänner", "Fern der Heimat", "Habe deine Hauptstadt auf einer Insel"),
}


def _response(language: Language) -> GameSchema:
    """What the Steam client returns: texts in one language only."""
    set_name, display_name, description = NAMES[language]
    return GameSchema(
        app_id=1158310,
        schema_version=34,
        schema_hash=123,
        sets=(
            AchievementSetSchema(set_id=0, dlc_app_id=None, archived=False, names={language: ""}),
            AchievementSetSchema(set_id=1, dlc_app_id=1303183, archived=False, names={language: set_name}),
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


class FakeSteam:
    def __init__(self) -> None:
        self.requested: list[tuple[int, Language]] = []

    def fetch_game_achievements(self, app_id: int, language: Language) -> GameSchema:
        self.requested.append((app_id, language))
        return _response(language)


class FakeStore:
    def __init__(self, state: Optional[SchemaState] = None) -> None:
        self.state = state
        self.saved: list[GameSchema] = []
        self.percentages: list[tuple[int, Mapping[str, float]]] = []

    def get_schema_state(self, app_id: int) -> Optional[SchemaState]:
        return self.state

    def save_game_schema(self, schema: GameSchema) -> None:
        self.saved.append(schema)

    def update_percentages(self, app_id: int, percentages: Mapping[str, float]) -> None:
        self.percentages.append((app_id, percentages))


def test_new_game_fetches_every_language_and_merges_texts():
    steam, store = FakeSteam(), FakeStore(state=None)

    GameImportService(steam, store).import_game(1158310)

    assert steam.requested == [(1158310, language) for language in Language]
    [schema] = store.saved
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


def test_unchanged_schema_fetches_one_language_and_only_updates_percentages():
    steam, store = FakeSteam(), FakeStore(state=SchemaState(schema_version=34, schema_hash=123))

    GameImportService(steam, store).import_game(1158310)

    assert steam.requested == [(1158310, Language.ENGLISH)]
    assert store.percentages == [(1158310, {"fp1_01_achievement": 4.2})]
    assert store.saved == []


@pytest.mark.parametrize("stored", [SchemaState(schema_version=33, schema_hash=123), SchemaState(schema_version=34, schema_hash=999)])
def test_changed_schema_does_a_full_import(stored: SchemaState):
    steam, store = FakeSteam(), FakeStore(state=stored)

    GameImportService(steam, store).import_game(1158310)

    assert steam.requested == [(1158310, language) for language in Language]
    assert len(store.saved) == 1
    assert store.percentages == []


def test_import_needs_a_language():
    with pytest.raises(ValueError):
        GameImportService(FakeSteam(), FakeStore(), languages=())
