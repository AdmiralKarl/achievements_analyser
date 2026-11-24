import json
from copy import deepcopy
from datetime import UTC, datetime
from typing import Optional, cast

import pytest
import requests

from achievements_analyser.crawler.steam_game_client import (
    SteamGameClient,
    SteamApiError,
    StoreItemUnavailableError,
    UnknownAppError,
    UnsupportedAppTypeError,
)
from achievements_analyser.game_dto import AchievementText, GameText
from achievements_analyser.game_enums import AppType, Language

# Same structure and fields as a real Steam response (extra fields we do not use, e.g. internal_key, left out)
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
                "groupid": 0,
            },
            {
                "internal_name": "ACH_DLC",
                "localized_name": "Secret",
                "localized_desc": "",
                "icon": "b.jpg",
                "icon_gray": "b_gray.jpg",
                "hidden": True,
                "archived": True,
                "player_percent_unlocked": "0.3",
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
            }
        ]
    }
}


def _store_item(**changes) -> dict:
    data = deepcopy(STORE_ITEMS_RESPONSE)
    data["response"]["store_items"][0].update(changes)
    return data


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


class FakeSession:
    """Stands in for requests.Session.

    Without error_type it returns `data` (by default the canned response above). With error_type it raises
    that error, with the full URL in the message (incl. the key, if one was sent), just like requests does.
    """

    def __init__(
        self,
        error_type: Optional[type[requests.RequestException]] = None,
        data: Optional[dict] = None,
        store_data: Optional[dict] = None,
    ):
        self.error_type = error_type
        self.data = GAME_ACHIEVEMENTS_RESPONSE if data is None else data
        self.store_data = STORE_ITEMS_RESPONSE if store_data is None else store_data
        self.calls: list[tuple[str, dict]] = []

    def get(self, url: str, params: dict, timeout: float) -> FakeResponse:
        self.calls.append((url, params))
        if self.error_type is not None:
            query = "&".join(f"{name}={value}" for name, value in params.items())
            raise self.error_type(f"failed for url: {url}?{query}")
        if url == SteamGameClient.GAME_ACHIEVEMENTS_URL:
            return FakeResponse(self.data)
        if url == SteamGameClient.STORE_ITEMS_URL:
            return FakeResponse(self.store_data)
        raise AssertionError(f"unexpected url {url}")

    def as_session(self) -> requests.Session:
        return cast(requests.Session, self)


def test_fetch_game_achievements_maps_fields_and_sets():
    session = FakeSession()
    result = SteamGameClient(session.as_session()).fetch_game_achievements(1158310, Language.GERMAN)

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

    assert dlc.hidden is True
    assert dlc.archived is True
    assert dlc.texts == {Language.GERMAN: AchievementText("Secret", "")}
    assert dlc.global_percent == 0.3
    assert dlc.set_id == 1

    assert session.calls == [(SteamGameClient.GAME_ACHIEVEMENTS_URL, {"appid": 1158310, "language": Language.GERMAN})]


def test_unknown_app_raises_instead_of_returning_an_empty_game():
    # This is what Steam answers for an app id that does not exist
    session = FakeSession(data={"response": {}}).as_session()

    with pytest.raises(UnknownAppError, match="999999999"):
        SteamGameClient(session).fetch_game_achievements(999999999, Language.ENGLISH)


def test_game_without_achievements_is_valid():
    # Dota 2 has no achievements, but still a schema (version, hash and the default set)
    data = {
        "response": {
            "schema_version": 11,
            "schema_hash": 358035769,
            "groups": [{"groupid": 0, "localized_name": "", "dlcappid": 0, "order": 0, "archived": False, "ispublic": True, "developeronly": False}],
        }
    }

    result = SteamGameClient(FakeSession(data=data).as_session()).fetch_game_achievements(570, Language.ENGLISH)

    assert (result.schema_version, result.schema_hash, result.achievements) == (11, 358035769, ())
    assert [achievement_set.set_id for achievement_set in result.sets] == [0]


@pytest.mark.parametrize(
    ("section", "field"),
    [("achievements", "groupid"), ("achievements", "player_percent_unlocked"), ("groups", "dlcappid"), ("groups", "order"), ("groups", "archived"), ("groups", "ispublic")],
)
def test_missing_field_raises_instead_of_guessing_a_default(section, field):
    data = deepcopy(GAME_ACHIEVEMENTS_RESPONSE)
    del data["response"][section][0][field]

    with pytest.raises(SteamApiError, match=f"Unexpected response format.*{field}"):
        SteamGameClient(FakeSession(data=data).as_session()).fetch_game_achievements(1158310, Language.ENGLISH)


@pytest.mark.parametrize(("ispublic", "developeronly"), [(False, False), (True, True)])
def test_hidden_set_is_kept_and_logged(caplog: pytest.LogCaptureFixture, ispublic: bool, developeronly: bool):
    data = deepcopy(GAME_ACHIEVEMENTS_RESPONSE)
    data["response"]["groups"][1].update(ispublic=ispublic, developeronly=developeronly)

    result = SteamGameClient(FakeSession(data=data).as_session()).fetch_game_achievements(1158310, Language.ENGLISH)

    assert [achievement_set.set_id for achievement_set in result.sets] == [0, 1]
    assert "Game 1158310, set 1: not public" in caplog.text


def test_public_sets_log_nothing(caplog: pytest.LogCaptureFixture):
    SteamGameClient(FakeSession().as_session()).fetch_game_achievements(1158310, Language.ENGLISH)

    assert caplog.text == ""


def test_achievement_in_unlisted_set_raises():
    data = deepcopy(GAME_ACHIEVEMENTS_RESPONSE)
    data["response"]["groups"].pop()  # ACH_DLC still points to set 1

    with pytest.raises(SteamApiError, match=r"did not list: \[1\]"):
        SteamGameClient(FakeSession(data=data).as_session()).fetch_game_achievements(1158310, Language.ENGLISH)


@pytest.mark.parametrize("error_type", [requests.HTTPError, requests.ConnectionError, requests.Timeout])
def test_request_errors_do_not_leak_api_key(error_type):
    session = FakeSession(error_type).as_session()

    with pytest.raises(SteamApiError) as excinfo:
        SteamGameClient(session)._get_json(SteamGameClient.GAME_ACHIEVEMENTS_URL, {"key": "SECRET123", "appid": 1})

    assert "SECRET123" not in str(excinfo.value)
    assert "key=***" in str(excinfo.value)
    assert excinfo.value.__context__ is None
    assert excinfo.value.__cause__ is None


def _fetch_store_item(store_data: Optional[dict] = None, app_id: int = 1623730):
    session = FakeSession(store_data=store_data)
    return SteamGameClient(session.as_session()).fetch_store_item(app_id, Language.GERMAN), session


def test_fetch_store_item_maps_fields_and_sends_language_and_country():
    item, session = _fetch_store_item()

    assert item.app_id == 1623730
    assert item.app_type is AppType.GAME
    assert item.release_date == datetime(2026, 7, 10, tzinfo=UTC)
    assert item.original_release_date == datetime(2024, 1, 19, tzinfo=UTC)
    assert item.is_early_access is False
    assert item.texts == {Language.GERMAN: GameText("Palworld", "Fange und sammle mysteriöse Kreaturen")}

    [(url, params)] = session.calls
    assert url == SteamGameClient.STORE_ITEMS_URL
    assert json.loads(params["input_json"]) == {
        "ids": [{"appid": 1623730}],
        "context": {"language": "german", "country_code": "US"},
        "data_request": {"include_basic_info": True, "include_release": True},
    }


def test_store_item_in_early_access():
    # Eco (382310): still in early access, the release date is the start of early access
    data = _store_item(id=382310, type=0, release={"steam_release_date": 1517875200, "is_early_access": True})

    item, _ = _fetch_store_item(data, app_id=382310)

    assert item.is_early_access is True
    assert item.release_date == datetime(2018, 2, 6, tzinfo=UTC)
    assert item.original_release_date is None


def test_store_item_without_description_and_release_date():
    # Portal has no short description, SteamVR only "original_release_date": 0
    data = _store_item(type=6, basic_info={}, release={"original_release_date": 0})

    item, _ = _fetch_store_item(data)

    assert item.app_type is AppType.SOFTWARE
    assert (item.release_date, item.original_release_date) == (None, None)
    assert item.texts[Language.GERMAN].short_description is None


@pytest.mark.parametrize("changes", [{"success": 15, "visible": False, "name": ""}, {"visible": False}])
def test_hidden_store_item_raises(changes):
    with pytest.raises(StoreItemUnavailableError, match="1623730"):
        _fetch_store_item(_store_item(**changes))


@pytest.mark.parametrize(("number", "name"), [(11, "music"), (4, "dlc"), (3, "movie"), (13, "tool")])
def test_unsupported_app_type_raises(number, name):
    with pytest.raises(UnsupportedAppTypeError, match=f"1623730 is of type {name}"):
        _fetch_store_item(_store_item(type=number))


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
