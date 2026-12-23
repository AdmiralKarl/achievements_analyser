import json
from copy import deepcopy
from datetime import UTC, datetime
from typing import Optional

import pytest
import requests

from achievements_analyser.core.game_dto import AchievementText, GameText
from achievements_analyser.core.game_enums import AppType, Language
from achievements_analyser.core.platform_api import StoreItemUnavailableError, UnsupportedAppTypeError
from achievements_analyser.crawler.steam_game_client import SteamGameClient
from achievements_analyser.crawler.steam_http import SteamApiError
from tests.crawler.http_fakes import FakeSession
from tests.fakes import FakeRateLimiter

# Same structure and fields as a real Steam response (extra fields we do not use, e.g. progress_type, left out)
GAME_ACHIEVEMENTS_RESPONSE = {
    "response": {
        "schema_version": 34,
        "schema_hash": 3659228068,
        "achievements": [
            {
                "internal_name": "ACH_BASE",
                "localized_name": "First",
                "localized_desc": "Do the first thing",
                "icon": "a.jpg",
                "icon_gray": "a_gray.jpg",
                "hidden": False,
                "archived": False,
                "player_percent_unlocked": "42.5",
                "internal_key": 256,
                "groupid": 0,
            },
            {
                "internal_name": "ACH_DLC",
                "localized_name": "Secret",
                # No "localized_desc": Steam leaves it out when the description is empty
                "icon": "b.jpg",
                "icon_gray": "b_gray.jpg",
                "hidden": True,
                "archived": True,
                "player_percent_unlocked": "0.3",
                "internal_key": 513,
                "groupid": 1,
            },
        ],
        "groups": [
            {"groupid": 0, "localized_name": "", "dlcappid": 0, "order": 0, "archived": False, "ispublic": True, "developeronly": False},
            {"groupid": 1, "localized_name": "Northern Lords", "dlcappid": 1303183, "order": 2, "archived": False, "ispublic": True, "developeronly": False},
        ],
    }
}

# Shaped like a real GetItems answer for Palworld (1623730) in German, after its early access ended (times rounded)
STORE_ITEMS_RESPONSE = {
    "response": {
        "store_items": [
            {
                "item_type": 0,
                "id": 1623730,
                "success": 1,
                "visible": True,
                "name": "Palworld",
                "appid": 1623730,
                "type": 0,
                "basic_info": {"short_description": "Fange und sammle mysteriöse Kreaturen"},
                "release": {
                    "steam_release_date": 1783641600,
                    "original_steam_release_date": 1705622400,
                    "release_from_early_access_date": 1783641600,
                    "release_from_early_access_style": 1,
                },
                "assets": {
                    "asset_url_format": "steam/apps/1623730/${FILENAME}?t=1795546914",
                    "header": "6912f19c43a95ff5fe514eedd35e68bf12335459/header.jpg",
                    "community_icon": "f5523077a8f4c923c2e8d8c17794b3319035fa73",
                },
            }
        ]
    }
}


def _store_item(**changes) -> dict:
    data = deepcopy(STORE_ITEMS_RESPONSE)
    data["response"]["store_items"][0].update(changes)
    return data


def _session(
    error_type: Optional[type[requests.RequestException]] = None,
    data: Optional[dict] = None,
    store_data: Optional[dict] = None,
) -> FakeSession:
    """Without error_type it returns `data` (by default the canned response above). With error_type it raises."""
    responses = {
        SteamGameClient.GAME_ACHIEVEMENTS_URL: GAME_ACHIEVEMENTS_RESPONSE if data is None else data,
        SteamGameClient.STORE_ITEMS_URL: STORE_ITEMS_RESPONSE if store_data is None else store_data,
    }
    # Game data needs no API key
    return FakeSession(responses, None, error_type)


def test_empty_achievements_response_is_a_game_without_schema():
    session = _session(data={"response": {}})
    result = SteamGameClient(session.as_session(), FakeRateLimiter()).fetch_game_achievements(294100, Language.ENGLISH)

    assert (result.app_id, result.schema_version, result.schema_hash, result.sets, result.achievements) == (294100, None, None, (), ())


@pytest.mark.parametrize("data", [{}, {"response": None}, {"response": []}])
def test_achievements_answer_without_response_object_raises(data):
    with pytest.raises(SteamApiError, match="no response object"):
        SteamGameClient(_session(data=data).as_session(), FakeRateLimiter()).fetch_game_achievements(294100, Language.ENGLISH)


def test_achievements_response_without_schema_version_raises():
    # Not empty, but incomplete: a format change, not a game without schema
    data = deepcopy(GAME_ACHIEVEMENTS_RESPONSE)
    del data["response"]["schema_version"]
    with pytest.raises(SteamApiError, match="Unexpected response format"):
        SteamGameClient(_session(data=data).as_session(), FakeRateLimiter()).fetch_game_achievements(1158310, Language.ENGLISH)


def test_fetch_game_achievements_maps_fields_and_sets():
    session = _session()
    result = SteamGameClient(session.as_session(), FakeRateLimiter()).fetch_game_achievements(1158310, Language.GERMAN)

    assert result.app_id == 1158310
    assert (result.schema_version, result.schema_hash) == (34, 3659228068)

    base_set, dlc_set = result.sets
    assert (base_set.set_id, base_set.dlc_app_id, base_set.display_order, base_set.archived) == (0, None, 0, False)
    assert base_set.names == {Language.GERMAN: ""}
    assert (dlc_set.set_id, dlc_set.dlc_app_id, dlc_set.display_order) == (1, 1303183, 2)
    assert dlc_set.names == {Language.GERMAN: "Northern Lords"}

    base, dlc = result.achievements
    assert base.api_name == "ACH_BASE"
    assert base.texts == {Language.GERMAN: AchievementText("First", "Do the first thing")}
    assert base.global_percent == 42.5
    assert base.hidden is False
    assert base.archived is False
    assert base.icon_url == "https://shared.akamai.steamstatic.com/community_assets/images/apps/1158310/a.jpg"
    assert base.set_id == 0
    assert (base.display_order, dlc.display_order) == (0, 1)  # position in Steam's list
    assert (base.internal_key, dlc.internal_key) == (256, 513)

    assert dlc.hidden is True
    assert dlc.archived is True
    assert dlc.texts == {Language.GERMAN: AchievementText("Secret", "")}
    assert dlc.global_percent == 0.3
    assert dlc.set_id == 1

    assert session.calls == [(SteamGameClient.GAME_ACHIEVEMENTS_URL, {"appid": 1158310, "language": Language.GERMAN})]


@pytest.mark.parametrize(
    ("section", "field"),
    [("achievements", "groupid"), ("achievements", "player_percent_unlocked"), ("achievements", "internal_key"), ("groups", "dlcappid"), ("groups", "order"), ("groups", "archived"), ("groups", "ispublic")],
)
def test_missing_field_raises_instead_of_guessing_a_default(section, field):
    data = deepcopy(GAME_ACHIEVEMENTS_RESPONSE)
    del data["response"][section][0][field]

    with pytest.raises(SteamApiError, match=f"Unexpected response format.*{field}"):
        SteamGameClient(_session(data=data).as_session(), FakeRateLimiter()).fetch_game_achievements(1158310, Language.ENGLISH)


@pytest.mark.parametrize(("ispublic", "developeronly"), [(False, False), (True, True)])
def test_hidden_set_is_kept_and_logged(caplog: pytest.LogCaptureFixture, ispublic: bool, developeronly: bool):
    data = deepcopy(GAME_ACHIEVEMENTS_RESPONSE)
    data["response"]["groups"][1].update(ispublic=ispublic, developeronly=developeronly)

    result = SteamGameClient(_session(data=data).as_session(), FakeRateLimiter()).fetch_game_achievements(1158310, Language.ENGLISH)

    assert [achievement_set.set_id for achievement_set in result.sets] == [0, 1]
    assert "Game 1158310, set 1: not public" in caplog.text


def test_public_sets_log_nothing(caplog: pytest.LogCaptureFixture):
    SteamGameClient(_session().as_session(), FakeRateLimiter()).fetch_game_achievements(1158310, Language.ENGLISH)

    assert caplog.text == ""


def test_achievement_in_unlisted_set_raises():
    data = deepcopy(GAME_ACHIEVEMENTS_RESPONSE)
    data["response"]["groups"].pop()  # ACH_DLC still points to set 1

    with pytest.raises(SteamApiError, match=r"did not list: \[1\]"):
        SteamGameClient(_session(data=data).as_session(), FakeRateLimiter()).fetch_game_achievements(1158310, Language.ENGLISH)


@pytest.mark.parametrize("error_type", [requests.HTTPError, requests.ConnectionError, requests.Timeout])
def test_request_errors_become_steam_api_errors(error_type):
    session = _session(error_type).as_session()

    with pytest.raises(SteamApiError) as excinfo:
        SteamGameClient(session, FakeRateLimiter()).fetch_game_achievements(1, Language.ENGLISH)

    assert isinstance(excinfo.value.__cause__, error_type)


def _fetch_store_item(store_data: Optional[dict] = None, app_id: int = 1623730):
    session = _session(store_data=store_data)
    return SteamGameClient(session.as_session(), FakeRateLimiter()).fetch_store_item(app_id, Language.GERMAN), session


def test_fetch_store_item_sends_language_and_country():
    # The fields themselves are checked against real answers in test_steam_responses.py
    item, session = _fetch_store_item()

    assert item.texts == {Language.GERMAN: GameText("Palworld", "Fange und sammle mysteriöse Kreaturen")}
    [(url, params)] = session.calls
    assert url == SteamGameClient.STORE_ITEMS_URL
    assert json.loads(params["input_json"]) == {
        "ids": [{"appid": 1623730}],
        "context": {"language": "german", "country_code": "US"},
        "data_request": {"include_basic_info": True, "include_release": True, "include_assets": True},
    }


def test_store_item_header_url_is_built_from_the_asset_format():
    item, _ = _fetch_store_item()

    assert item.header_url == (
        "https://shared.fastly.steamstatic.com/store_item_assets/"
        "steam/apps/1623730/6912f19c43a95ff5fe514eedd35e68bf12335459/header.jpg?t=1795546914"
    )


def test_store_item_without_assets_has_no_header():
    data = _store_item()
    del data["response"]["store_items"][0]["assets"]

    item, _ = _fetch_store_item(data)

    assert item.header_url is None


@pytest.mark.parametrize("assets", [{}, {"asset_url_format": "steam/apps/1623730/${FILENAME}"}, {"header": "a/header.jpg"}])
def test_store_item_with_incomplete_assets_has_no_header(assets: dict):
    item, _ = _fetch_store_item(_store_item(assets=assets))

    assert item.header_url is None


def test_dlc_release_dates_come_with_the_game():
    data = _store_item()
    data["response"]["store_items"] += [
        {"id": 11, "success": 1, "visible": True, "type": 4, "name": "DLC", "release": {"steam_release_date": 1615914000}},
        {"id": 12, "success": 1, "visible": True, "type": 4, "name": "No date yet", "release": {}},
        {"id": 13, "success": 15, "visible": False, "type": None, "name": "", "release": None},  # unknown to the store
    ]
    session = _session(store_data=data)

    # 14 is missing in the answer
    item = SteamGameClient(session.as_session(), FakeRateLimiter()).fetch_store_item(1623730, Language.GERMAN, (11, 12, 13, 14))

    [(_, params)] = session.calls
    assert json.loads(params["input_json"])["ids"] == [{"appid": app_id} for app_id in (1623730, 11, 12, 13, 14)]
    assert item.texts[Language.GERMAN].name == "Palworld"
    assert item.dlc_release_dates == {11: datetime(2021, 3, 16, 17, tzinfo=UTC)}


def test_invisible_store_item_raises():
    # success 1, but not visible; the case success 15 is a real answer in test_steam_responses.py
    with pytest.raises(StoreItemUnavailableError, match="1623730") as raised:
        _fetch_store_item(_store_item(visible=False))
    assert raised.value.name == "Palworld"


def test_invisible_store_item_without_name_has_none():
    with pytest.raises(StoreItemUnavailableError) as raised:
        _fetch_store_item(_store_item(success=15, visible=False, name=""))
    assert raised.value.name is None


@pytest.mark.parametrize(("number", "name"), [(11, "music"), (3, "movie"), (13, "tool")])  # dlc: real answer in test_steam_responses.py
def test_unsupported_app_type_raises(number, name):
    with pytest.raises(UnsupportedAppTypeError, match=f"1623730 is of type {name}") as raised:
        _fetch_store_item(_store_item(type=number))
    assert raised.value.type_name == name


def test_every_steam_app_type_number_is_mapped_exactly_once():
    supported, unsupported = SteamGameClient.APP_TYPES.keys(), SteamGameClient.UNSUPPORTED_APP_TYPES.keys()
    assert supported.isdisjoint(unsupported)
    assert sorted([*supported, *unsupported]) == list(range(15))
    assert sorted(SteamGameClient.APP_TYPES.values()) == sorted(AppType)


@pytest.mark.parametrize(
    "store_data",
    [
        _store_item(type=99),  # unknown EStoreAppType
        _store_item(id=440),  # answer for another app
        {"response": {}},  # what Steam sends without a country_code
        _store_item(release=None),  # null instead of an object
        _store_item(release={"steam_release_date": 10**20}),  # timestamp out of range
    ],
)
def test_unexpected_store_response_raises(store_data):
    with pytest.raises(SteamApiError, match="Unexpected store response format"):
        _fetch_store_item(store_data)


def test_missing_store_name_raises():
    data = deepcopy(STORE_ITEMS_RESPONSE)
    del data["response"]["store_items"][0]["name"]

    with pytest.raises(SteamApiError, match="name"):
        _fetch_store_item(data)
