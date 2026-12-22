"""SteamGameClient against real, saved Steam answers (steam_responses/, see refresh_steam_responses.py).

Every saved file is tested automatically: it must parse (or raise the error listed in EXPECTED_ERRORS) and the
result must be plausible. A new special case is just a new file. Each file below is kept for one feature,
named in the comment of its expectations. Percentages change daily and are never compared exactly.
"""

from collections import Counter
from datetime import UTC, datetime
from typing import Any, Final, Optional, cast

import pytest
import requests

from achievements_analyser.core.game_dto import AchievementText, GameSchema, StoreItem
from achievements_analyser.core.game_enums import AppType
from achievements_analyser.core.platform_api import PlatformApiError, StoreItemUnavailableError, UnsupportedAppTypeError
from achievements_analyser.crawler.steam_game_client import SteamGameClient
from tests.crawler.refresh_steam_responses import FETCHERS, LANGUAGE, load_case, saved_cases
from tests.fakes import FakeRateLimiter

CASES: Final = saved_cases()


class _SavedResponse:
    def __init__(self, data: Any) -> None:
        self._data = data

    def raise_for_status(self) -> None:
        pass

    def json(self) -> Any:
        return self._data


class _ReplaySession:
    """Answers every request with the saved Steam answer; the request itself is built by the client as usual."""

    def __init__(self, kind: str, app_id: int) -> None:
        self._data = load_case(kind, app_id)["response"]

    def get(self, url: str, params: dict[str, Any], headers: Optional[dict[str, str]], timeout: float) -> _SavedResponse:
        return _SavedResponse(self._data)


def _fetch(kind: str, app_id: int) -> object:
    client = SteamGameClient(cast(requests.Session, _ReplaySession(kind, app_id)), FakeRateLimiter())
    return FETCHERS[kind](client, app_id, LANGUAGE)


def _achievements(app_id: int) -> GameSchema:
    return cast(GameSchema, _fetch("achievements", app_id))


def _store_item(app_id: int) -> StoreItem:
    return cast(StoreItem, _fetch("store", app_id))


# --- Every saved file ---

EXPECTED_ERRORS: Final[dict[tuple[str, int], type[PlatformApiError]]] = {
    ("store", 1303183): UnsupportedAppTypeError,  # Crusader Kings III: Northern Lords, a DLC
    ("store", 999999999): StoreItemUnavailableError,  # no such app: success 15, not visible
}


@pytest.mark.parametrize(("kind", "app_id"), CASES, ids=[f"{kind}/{app_id}" for kind, app_id in CASES])
def test_every_saved_response_parses_to_a_plausible_result(kind: str, app_id: int):
    expected_error = EXPECTED_ERRORS.get((kind, app_id))
    if expected_error is not None:
        with pytest.raises(expected_error, match=str(app_id)):
            _fetch(kind, app_id)
        return

    result = _fetch(kind, app_id)

    if isinstance(result, GameSchema):
        assert result.app_id == app_id
        api_names = [achievement.api_name for achievement in result.achievements]
        assert len(set(api_names)) == len(api_names)
        assert len({achievement.internal_key for achievement in result.achievements}) == len(api_names)
        for achievement in result.achievements:
            assert achievement.texts[LANGUAGE].display_name
            assert 0.0 <= achievement.global_percent <= 100.0
    else:
        assert isinstance(result, StoreItem)
        assert result.app_id == app_id
        assert result.texts[LANGUAGE].name


def test_every_expected_error_has_a_saved_response():
    assert set(EXPECTED_ERRORS) <= set(CASES)


# --- Achievements: one feature per file ---

# Per set: (set_id, dlc_app_id, display_order, number of achievements, English name)
type SetRow = tuple[int, Optional[int], int, int, str]

EXPECTED_SETS: Final[dict[int, list[SetRow]]] = {
    # Portal 2: the default set is empty, the achievements are in two categories
    620: [
        (0, None, 0, 0, ""),
        (1, None, 1, 22, "Cooperative"),
        (2, None, 0, 29, "Single Player"),
    ],
    # shapez 2: default set with achievements plus categories; display_order differs from set_id
    2162800: [
        (0, None, 0, 48, ""),
        (1, None, 0, 14, "Classic Mode"),
        (2, None, 2, 10, "Manufacture Mode"),
        (3, None, 4, 4, "Completion"),
        (4, None, 1, 5, "Classic Mode - Hexagonal"),
        (5, None, 3, 2, "Wires"),
    ],
    # Crusader Kings III: one set per DLC, all with display_order 0
    1158310: [
        (0, None, 0, 56, ""),
        (1, 1303183, 0, 10, "Northern Lords"),
        (2, 1303182, 0, 20, "Royal Court"),
        (3, 1303184, 0, 11, "Fate of Iberia"),
        (4, 2311920, 0, 20, "Tours & Tournaments"),
        (5, 2313540, 0, 10, "Legacy of Persia"),
        (6, 2671060, 0, 11, "Legends of the Dead"),
        (7, 2671070, 0, 20, "Roads to Power"),
        (8, 3315510, 0, 10, "Khans of the Steppe"),
        (9, 3315530, 0, 20, "All Under Heaven"),
        (10, 4232900, 0, 10, "By God Alone"),
        (11, 4232910, 0, 20, "Silk & Silver"),
    ],
    # Dota 2: no achievements at all, but still a schema with the (empty) default set
    570: [
        (0, None, 0, 0, ""),
    ],
}


# RimWorld: a real game without achievements and without any schema. Steam gives exactly the same empty answer
# for an app that does not exist (999999999); only the store data tells the two apart.
@pytest.mark.parametrize("app_id", [294100, 999999999])
def test_game_without_achievement_schema(app_id: int):
    schema = _achievements(app_id)

    assert (schema.schema_version, schema.schema_hash, schema.sets, schema.achievements) == (None, None, (), ())


@pytest.mark.parametrize("app_id", EXPECTED_SETS)
def test_sets(app_id: int):
    schema = _achievements(app_id)

    per_set = Counter(achievement.set_id for achievement in schema.achievements)
    rows = [(s.set_id, s.dlc_app_id, s.display_order, per_set[s.set_id], s.names[LANGUAGE]) for s in schema.sets]
    assert rows == EXPECTED_SETS[app_id]


def test_achievement_fields_of_a_real_achievement():
    # Portal 2's first achievement, in the "Single Player" category
    schema = _achievements(620)

    wake_up_call = schema.achievements[0]
    assert wake_up_call.api_name == "ACH.SURVIVE_CONTAINER_RIDE"
    assert wake_up_call.texts == {LANGUAGE: AchievementText("Wake Up Call", "Survive the manual override")}
    assert (wake_up_call.set_id, wake_up_call.hidden, wake_up_call.archived) == (2, False, False)
    assert wake_up_call.icon_url == "https://shared.akamai.steamstatic.com/community_assets/images/apps/620/SURVIVE_CONTAINER_RIDE.jpg"
    assert wake_up_call.icon_gray_url.endswith("/620/SURVIVE_CONTAINER_RIDE_BW.jpg")


def test_display_order_is_the_position_in_steams_list():
    # Portal 2 lists its single player achievements in story order: "Wake Up Call" before "You Monster"
    schema = _achievements(620)

    assert [achievement.display_order for achievement in schema.achievements] == list(range(len(schema.achievements)))
    assert [achievement.api_name for achievement in schema.achievements[:3]] == ["ACH.SURVIVE_CONTAINER_RIDE", "ACH.WAKE_UP", "ACH.LASER"]


def test_achievements_without_description():
    # Planet Coaster: Steam leaves "localized_desc" out for 19 of 22 achievements, the description is then empty
    schema = _achievements(367450)

    descriptions = [achievement.texts[LANGUAGE].description for achievement in schema.achievements]
    assert len(descriptions) == 22
    assert descriptions.count("") == 19


# --- Store: one feature per file ---


def test_store_item_after_early_access():
    # Palworld: left early access, so the release date is the full release and the original one its start
    item = _store_item(1623730)

    assert (item.app_type, item.is_early_access) == (AppType.GAME, False)
    assert item.release_date == datetime(2026, 7, 10, 3, 6, 12, tzinfo=UTC)
    assert item.original_release_date == datetime(2024, 1, 19, 7, 59, 35, tzinfo=UTC)


def test_store_item_in_early_access():
    # Eco: still in early access, the release date is the start of early access
    item = _store_item(382310)

    assert item.is_early_access is True
    assert item.release_date == datetime(2018, 2, 6, 17, 59, tzinfo=UTC)
    assert item.original_release_date is None


def test_store_item_without_short_description():
    # Portal: too old for a short description in the store
    assert _store_item(400).texts[LANGUAGE].short_description is None


def test_store_item_without_release_date():
    # SteamVR: Steam sends only "original_release_date": 0
    item = _store_item(250820)

    assert (item.release_date, item.original_release_date) == (None, None)


def test_store_item_header_with_hash():
    # Palworld: newer pictures sit in a folder named by a hash, so a new header gets a new URL
    assert _store_item(1623730).header_url == (
        "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/1623730/6912f19c43a95ff5fe514eedd35e68bf12335459/header.jpg?t=1795546914"
    )


def test_store_item_header_without_hash():
    # Portal: an old header directly in the app's folder
    assert _store_item(400).header_url == (
        "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/400/header.jpg?t=1745368554"
    )


def test_store_item_of_software():
    # Wallpaper Engine: software, not a game, but with achievements
    assert _store_item(431960).app_type is AppType.SOFTWARE
