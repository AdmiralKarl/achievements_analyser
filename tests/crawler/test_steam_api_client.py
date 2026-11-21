from copy import deepcopy
from typing import Optional, cast

import pytest
import requests

from achievements_analyser.crawler.steam_api_client import SteamApiClient, SteamApiError, UnknownAppError
from achievements_analyser.game_dto import AchievementText
from achievements_analyser.language import Language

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
            {"groupid": 0, "localized_name": "", "dlcappid": 0, "archived": False},
            {"groupid": 1, "localized_name": "Northern Lords", "dlcappid": 1303183, "archived": False},
        ],
    }
}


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

    def __init__(self, error_type: Optional[type[requests.RequestException]] = None, data: Optional[dict] = None):
        self.error_type = error_type
        self.data = GAME_ACHIEVEMENTS_RESPONSE if data is None else data
        self.calls: list[tuple[str, dict]] = []

    def get(self, url: str, params: dict, timeout: float) -> FakeResponse:
        self.calls.append((url, params))
        if self.error_type is not None:
            query = "&".join(f"{name}={value}" for name, value in params.items())
            raise self.error_type(f"failed for url: {url}?{query}")
        if url == SteamApiClient.GAME_ACHIEVEMENTS_URL:
            return FakeResponse(self.data)
        raise AssertionError(f"unexpected url {url}")

    def as_session(self) -> requests.Session:
        return cast(requests.Session, self)


def test_fetch_game_achievements_maps_fields_and_sets():
    session = FakeSession()
    result = SteamApiClient(session.as_session()).fetch_game_achievements(1158310, Language.GERMAN)

    assert result.app_id == 1158310
    assert (result.schema_version, result.schema_hash) == (34, 3659228068)

    base_set, dlc_set = result.sets
    assert (base_set.set_id, base_set.dlc_app_id, base_set.archived) == (0, None, False)
    assert base_set.names == {Language.GERMAN: ""}
    assert (dlc_set.set_id, dlc_set.dlc_app_id) == (1, 1303183)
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

    assert session.calls == [(SteamApiClient.GAME_ACHIEVEMENTS_URL, {"appid": 1158310, "language": Language.GERMAN})]


def test_unknown_app_raises_instead_of_returning_an_empty_game():
    # This is what Steam answers for an app id that does not exist
    session = FakeSession(data={"response": {}}).as_session()

    with pytest.raises(UnknownAppError, match="999999999"):
        SteamApiClient(session).fetch_game_achievements(999999999, Language.ENGLISH)


def test_game_without_achievements_is_valid():
    # Dota 2 has no achievements, but still a schema (version, hash and the base game set)
    data = {
        "response": {
            "schema_version": 11,
            "schema_hash": 358035769,
            "groups": [{"groupid": 0, "localized_name": "", "dlcappid": 0, "archived": False}],
        }
    }

    result = SteamApiClient(FakeSession(data=data).as_session()).fetch_game_achievements(570, Language.ENGLISH)

    assert (result.schema_version, result.schema_hash, result.achievements) == (11, 358035769, ())
    assert [achievement_set.set_id for achievement_set in result.sets] == [0]


@pytest.mark.parametrize(
    ("section", "field"),
    [("achievements", "groupid"), ("achievements", "player_percent_unlocked"), ("groups", "dlcappid"), ("groups", "archived")],
)
def test_missing_field_raises_instead_of_guessing_a_default(section, field):
    data = deepcopy(GAME_ACHIEVEMENTS_RESPONSE)
    del data["response"][section][0][field]

    with pytest.raises(SteamApiError, match=f"Unexpected response format.*{field}"):
        SteamApiClient(FakeSession(data=data).as_session()).fetch_game_achievements(1158310, Language.ENGLISH)


def test_achievement_in_unlisted_set_raises():
    data = deepcopy(GAME_ACHIEVEMENTS_RESPONSE)
    data["response"]["groups"].pop()  # ACH_DLC still points to set 1

    with pytest.raises(SteamApiError, match=r"did not list: \[1\]"):
        SteamApiClient(FakeSession(data=data).as_session()).fetch_game_achievements(1158310, Language.ENGLISH)


@pytest.mark.parametrize("error_type", [requests.HTTPError, requests.ConnectionError, requests.Timeout])
def test_request_errors_do_not_leak_api_key(error_type):
    session = FakeSession(error_type).as_session()

    with pytest.raises(SteamApiError) as excinfo:
        SteamApiClient(session)._get_json(SteamApiClient.GAME_ACHIEVEMENTS_URL, {"key": "SECRET123", "appid": 1})

    assert "SECRET123" not in str(excinfo.value)
    assert "key=***" in str(excinfo.value)
    assert excinfo.value.__context__ is None
    assert excinfo.value.__cause__ is None
