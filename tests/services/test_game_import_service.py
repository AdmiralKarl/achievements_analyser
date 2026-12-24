"""GameImportService with fakes for Steam and the database (no Docker needed)."""

from collections.abc import Collection, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from typing import Optional

import pytest

from achievements_analyser.core.game_dto import (
    AchievementText,
    GameSchema,
    GameText,
    SchemaState,
    SkippedApp,
    StoreItem,
)
from achievements_analyser.core.game_enums import AppType, Language, SkipReason
from achievements_analyser.core.platform_api import PlatformApiError, StoreItemUnavailableError, UnsupportedAppTypeError
from achievements_analyser.services.game_import_service import GameImportService, ImportResult
from tests.factories import (
    make_achievement_schema,
    make_game_schema,
    make_game_without_schema,
    make_set_schema,
    make_store_item,
)
from tests.fakes import FakeTransactions

NAMES = {
    Language.ENGLISH: ("Northern Lords", "Far from Home", "Have your capital on an island"),
    Language.GERMAN: ("Nordmänner", "Fern der Heimat", "Habe deine Hauptstadt auf einer Insel"),
}
DLC_RELEASE_DATE = datetime(2021, 3, 16, tzinfo=UTC)
GAME_TEXTS = {
    Language.ENGLISH: GameText("Crusader Kings III", "Paradox Development Studio brings you the sequel"),
    Language.GERMAN: GameText("Crusader Kings III", "Paradox Development Studio präsentiert die Fortsetzung"),
}


def _response(language: Language) -> GameSchema:
    """What the Steam client returns: texts in one language only."""
    set_name, display_name, description = NAMES[language]
    achievement = make_achievement_schema(
        "fp1_01_achievement", set_id=1, global_percent=4.2, texts={language: AchievementText(display_name, description)}
    )
    sets = (make_set_schema(names={language: ""}), make_set_schema(1, dlc_app_id=1303183, names={language: set_name}))
    return make_game_schema(achievement, app_id=1158310, schema_version=34, schema_hash=123, sets=sets)


def _store_response(language: Language) -> StoreItem:
    return make_store_item(1158310, release_date=datetime(2020, 9, 1, tzinfo=UTC), texts={language: GAME_TEXTS[language]})


class FakeGameDataApi:
    def __init__(self, has_schema: bool = True, store_error: Optional[PlatformApiError] = None) -> None:
        self.transactions: Optional[FakeTransactions[FakeStore]] = None  # set by _service
        self.has_schema = has_schema
        self.store_error = store_error
        self.requested: list[tuple[int, Language]] = []
        self.store_requested: list[tuple[int, Language]] = []
        self.dlcs_requested: list[tuple[int, ...]] = []

    def fetch_game_achievements(self, app_id: int, language: Language) -> GameSchema:
        self._assert_no_transaction()
        self.requested.append((app_id, language))
        return _response(language) if self.has_schema else make_game_without_schema(app_id)

    def fetch_store_item(self, app_id: int, language: Language, dlc_app_ids: Collection[int] = ()) -> StoreItem:
        self._assert_no_transaction()
        self.store_requested.append((app_id, language))
        self.dlcs_requested.append(tuple(dlc_app_ids))
        if self.store_error is not None:
            raise self.store_error
        return replace(_store_response(language), dlc_release_dates=dict.fromkeys(dlc_app_ids, DLC_RELEASE_DATE))

    def _assert_no_transaction(self) -> None:
        if self.transactions is not None:
            self.transactions.assert_closed("Steam")


class FakeStore:
    def __init__(self, state: Optional[SchemaState] = None) -> None:
        self.state = state
        self.saved: list[tuple[GameSchema, StoreItem]] = []
        self.store_items: list[StoreItem] = []
        self.percentages: list[tuple[int, Mapping[str, float], Mapping[str, int], bool]] = []
        self.checks: list[int] = []
        self.skipped: list[SkippedApp] = []
        self.unskipped: list[int] = []

    def get_schema_state(self, app_id: int) -> Optional[SchemaState]:
        return self.state

    def save_game(self, schema: GameSchema, store_item: StoreItem) -> None:
        self.saved.append((schema, store_item))

    def save_store_item(self, store_item: StoreItem) -> None:
        self.store_items.append(store_item)

    def note_percentages_check(self, app_id: int) -> None:
        self.checks.append(app_id)

    def update_percentages(
        self, app_id: int, percentages: Mapping[str, float], display_orders: Mapping[str, int], *, game_fetched: bool
    ) -> None:
        self.percentages.append((app_id, percentages, display_orders, game_fetched))

    def save_skipped_app(self, skipped: SkippedApp) -> None:
        self.skipped.append(skipped)

    def delete_skipped_app(self, app_id: int) -> None:
        self.unskipped.append(app_id)


def _service(steam: FakeGameDataApi, store: FakeStore, languages: Optional[tuple[Language, ...]] = None) -> GameImportService:
    transactions = FakeTransactions(store)
    steam.transactions = transactions
    if languages is None:
        return GameImportService(steam, transactions)
    return GameImportService(steam, transactions, languages)


def test_a_full_import_makes_as_many_steam_calls_as_announced():
    steam = FakeGameDataApi()

    _service(steam, FakeStore(state=None)).import_game(1158310)

    assert len(steam.requested) + len(steam.store_requested) == GameImportService.API_CALLS_PER_LANGUAGE * len(Language)


@pytest.mark.parametrize("state", [None, SchemaState(schema_version=34, schema_hash=123)])
def test_the_dlc_dates_come_with_the_first_store_call(state: Optional[SchemaState]):
    """Also if the schema is unchanged."""
    steam, store = FakeGameDataApi(), FakeStore(state)

    _service(steam, store).import_game(1158310)

    assert steam.dlcs_requested == [(1303183,), *[()] * (len(Language) - 1)]
    [store_item] = store.store_items or [store_item for _, store_item in store.saved]
    assert store_item.dlc_release_dates == {1303183: DLC_RELEASE_DATE}


def test_new_game_fetches_every_language_and_merges_texts():
    steam, store = FakeGameDataApi(), FakeStore(state=None)

    assert _service(steam, store).import_game(1158310) is ImportResult.IMPORTED

    assert steam.requested == [(1158310, language) for language in Language]
    assert steam.store_requested == [(1158310, language) for language in Language]
    assert store.unskipped == [1158310]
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
    steam, store = FakeGameDataApi(), FakeStore(state=SchemaState(schema_version=34, schema_hash=123))

    assert _service(steam, store).import_game(1158310) is ImportResult.UPDATED

    assert steam.requested == [(1158310, Language.ENGLISH)]
    assert store.percentages == [(1158310, {"fp1_01_achievement": 4.2}, {"fp1_01_achievement": 0}, True)]
    assert store.saved == []
    # Store texts can change without a schema change, so they are fetched in every language anyway
    assert steam.store_requested == [(1158310, language) for language in Language]
    [store_item] = store.store_items
    assert store_item.texts == GAME_TEXTS


@pytest.mark.parametrize("stored", [SchemaState(schema_version=33, schema_hash=123), SchemaState(schema_version=34, schema_hash=999)])
def test_changed_schema_does_a_full_import(stored: SchemaState):
    steam, store = FakeGameDataApi(), FakeStore(state=stored)

    _service(steam, store).import_game(1158310)

    assert steam.requested == [(1158310, language) for language in Language]
    assert len(store.saved) == 1
    assert store.percentages == []
    assert store.store_items == []


def test_full_import_saves_everything_again_with_an_unchanged_schema():
    steam, store = FakeGameDataApi(), FakeStore(state=SchemaState(schema_version=34, schema_hash=123))

    assert _service(steam, store).import_game(1158310, full=True) is ImportResult.IMPORTED

    assert steam.requested == [(1158310, language) for language in Language]
    assert len(store.saved) == 1
    assert (store.percentages, store.store_items) == ([], [])


def test_check_percentages_makes_one_call_and_updates_only_them():
    steam, store = FakeGameDataApi(), FakeStore(state=SchemaState(schema_version=34, schema_hash=123))

    assert _service(steam, store).check_percentages(1158310)

    assert (len(steam.requested), steam.store_requested) == (1, [])
    assert store.checks == [1158310]
    assert store.percentages == [(1158310, {"fp1_01_achievement": 4.2}, {"fp1_01_achievement": 0}, False)]
    assert (store.saved, store.store_items) == ([], [])


@pytest.mark.parametrize("has_schema", [True, False])
def test_check_percentages_saves_nothing_with_another_schema(has_schema: bool):
    steam, store = FakeGameDataApi(has_schema), FakeStore(state=SchemaState(schema_version=34, schema_hash=999))

    assert not _service(steam, store).check_percentages(1158310)

    assert (store.percentages, store.saved) == ([], [])


def test_check_percentages_is_noted_even_if_steam_fails():
    class FailingApi(FakeGameDataApi):
        def fetch_game_achievements(self, app_id: int, language: Language) -> GameSchema:
            raise PlatformApiError("Steam is down")

    store = FakeStore(state=SchemaState(schema_version=34, schema_hash=123))

    with pytest.raises(PlatformApiError):
        _service(FailingApi(), store).check_percentages(1158310)
    assert store.checks == [1158310]


def test_new_game_without_schema_is_stored_and_fetched_in_one_language():
    steam, store = FakeGameDataApi(has_schema=False), FakeStore(state=None)

    _service(steam, store).import_game(1158310)

    assert steam.requested == [(1158310, Language.ENGLISH)]
    [(schema, store_item)] = store.saved
    assert (schema.schema_version, schema.schema_hash, schema.sets, schema.achievements) == (None, None, (), ())
    assert store_item.texts == GAME_TEXTS


def test_game_still_without_schema_only_updates_store_data():
    steam, store = FakeGameDataApi(has_schema=False), FakeStore(state=SchemaState(schema_version=None, schema_hash=None))

    _service(steam, store).import_game(1158310)

    assert steam.requested == [(1158310, Language.ENGLISH)]
    assert store.saved == []
    assert store.percentages == [(1158310, {}, {}, True)]
    assert len(store.store_items) == 1


@pytest.mark.parametrize("full", [False, True])
def test_game_that_loses_its_schema_keeps_the_stored_one(caplog: pytest.LogCaptureFixture, full: bool):
    steam, store = FakeGameDataApi(has_schema=False), FakeStore(state=SchemaState(schema_version=34, schema_hash=123))

    assert _service(steam, store).import_game(1158310, full=full) is ImportResult.UPDATED

    assert steam.requested == [(1158310, Language.ENGLISH)]
    assert (store.saved, store.percentages) == ([], [])
    assert len(store.store_items) == 1
    assert "kept the stored schema" in caplog.text


def test_game_that_gets_a_schema_does_a_full_import():
    steam, store = FakeGameDataApi(), FakeStore(state=SchemaState(schema_version=None, schema_hash=None))

    _service(steam, store).import_game(1158310)

    assert steam.requested == [(1158310, language) for language in Language]
    [(schema, _)] = store.saved
    assert len(schema.achievements) == 1


# Crusader Kings III: Northern Lords is a DLC with achievements of its own; F1 2019 is delisted but keeps its name
@pytest.mark.parametrize(
    ("error", "reason", "detail"),
    [
        (UnsupportedAppTypeError(1158310, "dlc"), SkipReason.UNSUPPORTED_TYPE, "dlc"),
        (StoreItemUnavailableError(1158310, "F1® 2019"), SkipReason.STORE_UNAVAILABLE, "F1® 2019"),
        (StoreItemUnavailableError(1158310, None), SkipReason.STORE_UNAVAILABLE, None),
    ],
)
def test_app_the_store_rejects_is_noted_with_its_achievement_count(error: PlatformApiError, reason: SkipReason, detail: Optional[str]):
    steam, store = FakeGameDataApi(store_error=error), FakeStore(state=None)

    assert _service(steam, store).import_game(1158310) is ImportResult.SKIPPED

    assert store.skipped == [SkippedApp(1158310, reason, detail, achievement_count=1)]
    assert (store.saved, store.unskipped) == ([], [])
    # The store fails on the first language; the other languages are not asked
    assert steam.store_requested == [(1158310, Language.ENGLISH)]


def test_other_steam_errors_are_raised_and_not_noted():
    steam, store = FakeGameDataApi(store_error=PlatformApiError("timeout")), FakeStore(state=None)

    with pytest.raises(PlatformApiError, match="timeout"):
        _service(steam, store).import_game(1158310)

    assert store.skipped == []


@pytest.mark.parametrize(
    ("steam", "state"),
    [
        (FakeGameDataApi(), None),  # new game
        (FakeGameDataApi(), SchemaState(schema_version=34, schema_hash=123)),  # schema unchanged
        (FakeGameDataApi(), SchemaState(schema_version=33, schema_hash=123)),  # schema changed
    ],
)
def test_one_transaction_reads_and_one_writes(steam: FakeGameDataApi, state: Optional[SchemaState]):
    service = _service(steam, FakeStore(state=state))
    assert steam.transactions is not None

    service.import_game(1158310)

    assert (steam.transactions.commits, steam.transactions.rollbacks) == (2, 0)


def test_a_skipped_app_needs_only_the_writing_transaction():
    steam = FakeGameDataApi(store_error=UnsupportedAppTypeError(1158310, "dlc"))
    service = _service(steam, FakeStore(state=None))
    assert steam.transactions is not None

    service.import_game(1158310)

    assert steam.transactions.commits == 1


def test_import_needs_a_language():
    with pytest.raises(ValueError, match="At least one language"):
        _service(FakeGameDataApi(), FakeStore(), languages=())
