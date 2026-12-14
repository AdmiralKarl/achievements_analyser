"""SteamAccountClient with a fake HTTP session (CONVENTIONS.md §8: tests never call Steam)."""

from datetime import UTC, datetime
from typing import Any, Optional, cast

import pytest
import requests

from achievements_analyser.core.account_dto import AccountProfile, AchievementUnlock, OwnedGameEntry, ProfilePage
from achievements_analyser.core.platform_api import (
    AccountNotFoundError,
    AchievementsHiddenError,
    GamesHiddenError,
    InvalidAccountRefError,
)
from achievements_analyser.crawler.steam_account_client import SteamAccountClient
from achievements_analyser.crawler.steam_http import SteamApiError
from achievements_analyser.crawler.steam_profile_page_client import SteamProfilePageClient
from tests.fakes import FakeRateLimiter

STEAM_ID = "76561198000000003"
API_KEY = "SECRET123"
AVATAR_URL = "https://avatars.fastly.steamstatic.com/37d35649cffec21d6e095e33406eda19c16ad75f_full.jpg"

# Shaped like the real answers (fields we do not use left out)
RESPONSES: dict[str, dict[str, Any]] = {
    SteamAccountClient.RESOLVE_VANITY_URL: {"response": {"steamid": STEAM_ID, "success": 1}},
    SteamAccountClient.PLAYER_SUMMARIES_URL: {
        "response": {
            "players": [
                {
                    "steamid": STEAM_ID,
                    "personaname": "Dave6767",
                    "communityvisibilitystate": 3,  # as the key's owner sees it, not used
                    "lastlogoff": 1795315207,
                    "avatar": AVATAR_URL.replace("_full", ""),
                    "avatarmedium": AVATAR_URL.replace("_full", "_medium"),
                    "avatarfull": AVATAR_URL,
                }
            ]
        }
    },
    SteamAccountClient.OWNED_GAMES_URL: {
        "response": {
            "game_count": 2,
            "games": [
                {"appid": 620, "name": "Portal 2", "playtime_forever": 1752, "has_community_visible_stats": True},
                {"appid": 4000, "name": "Garry's Mod", "playtime_forever": 0, "playtime_2weeks": 0},
            ],
        }
    },
    SteamAccountClient.PLAYER_ACHIEVEMENTS_URL: {
        "playerstats": {
            "steamID": STEAM_ID,
            "gameName": "Portal 2",
            "success": True,
            "achievements": [
                {"apiname": "ACH.SURVIVE_CONTAINER_RIDE", "achieved": 1, "unlocktime": 1498320681},
                {"apiname": "ACH.OLD", "achieved": 1, "unlocktime": 0},
                {"apiname": "ACH.LOCKED", "achieved": 0, "unlocktime": 0},
            ],
        }
    },
}


class FakeResponse:
    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict[str, Any]:
        return self._data


class FakeSession:
    """Answers each Steam URL with the canned response; `overrides` replaces single answers."""

    def __init__(self, overrides: Optional[dict[str, dict[str, Any]]] = None) -> None:
        self.responses = {**RESPONSES, **(overrides or {})}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def get(self, url: str, params: dict[str, Any], headers: dict[str, str], timeout: float) -> FakeResponse:
        assert headers == {"x-webapi-key": API_KEY}
        self.calls.append((url, params))
        return FakeResponse(self.responses[url])


class FakeProfilePages:
    def fetch_profile_page(self, external_id: str) -> ProfilePage:
        return ProfilePage(public=True, shows_games=False)


def _client(session: FakeSession) -> SteamAccountClient:
    pages = cast(SteamProfilePageClient, FakeProfilePages())
    return SteamAccountClient(cast(requests.Session, session), FakeRateLimiter(), API_KEY, pages)


@pytest.mark.parametrize(
    "ref",
    [
        STEAM_ID,
        f"  {STEAM_ID} ",
        f"https://steamcommunity.com/profiles/{STEAM_ID}",
        f"https://steamcommunity.com/profiles/{STEAM_ID}/",
        f"steamcommunity.com/profiles/{STEAM_ID}",
    ],
)
def test_steam_id_and_profile_url_need_no_request(ref: str):
    session = FakeSession()

    assert _client(session).resolve_account_id(ref) == STEAM_ID
    assert session.calls == []


def test_custom_url_is_resolved_with_the_key():
    session = FakeSession()

    assert _client(session).resolve_account_id("https://steamcommunity.com/id/dave_6767/") == STEAM_ID
    assert session.calls == [(SteamAccountClient.RESOLVE_VANITY_URL, {"vanityurl": "dave_6767"})]


def test_unknown_custom_url_raises():
    session = FakeSession({SteamAccountClient.RESOLVE_VANITY_URL: {"response": {"success": 42, "message": "No match"}}})

    with pytest.raises(AccountNotFoundError, match="nobody"):
        _client(session).resolve_account_id("https://steamcommunity.com/id/nobody")


@pytest.mark.parametrize(
    "ref",
    [
        "hallo",
        "12345",
        "https://store.steampowered.com/app/620",
        "https://steamcommunity.com/groups/x",
        "7656119" + "\u0660" * 9 + "\u0663",  # Arabic-Indic digits
        "https://steamcommunity.com/profiles/7656119" + "\uff10" * 9 + "\uff13",  # fullwidth digits
    ],
)
def test_anything_else_is_rejected(ref: str):
    with pytest.raises(InvalidAccountRefError, match="Not a SteamID64"):
        _client(FakeSession()).resolve_account_id(ref)


# The first and the last player account, and one after the prefix 7656119
@pytest.mark.parametrize("steam_id", ["76561197960265728", "76561202255233023", "76561200000000000"])
def test_whole_range_of_player_ids_is_accepted(steam_id: str):
    assert _client(FakeSession()).resolve_account_id(steam_id) == steam_id


@pytest.mark.parametrize(
    "ref",
    [
        "76561197960265727",
        "76561202255233024",
        "10358279100000000",  # a group
        "https://steamcommunity.com/profiles/76561190000000000",
    ],
)
def test_ids_outside_the_player_range_are_rejected(ref: str):
    with pytest.raises(InvalidAccountRefError, match="Not a SteamID64 of a player"):
        _client(FakeSession()).resolve_account_id(ref)


def test_fetch_profile_with_last_logoff():
    session = FakeSession()

    profile = _client(session).fetch_profile(STEAM_ID)

    assert profile == AccountProfile(STEAM_ID, "Dave6767", datetime(2026, 11, 22, 2, 40, 7, tzinfo=UTC), AVATAR_URL)
    assert session.calls == [(SteamAccountClient.PLAYER_SUMMARIES_URL, {"steamids": STEAM_ID})]


def test_fetch_profile_without_last_logoff():
    # As Steam answers for profiles it does not show to the key's owner
    player = {"steamid": STEAM_ID, "personaname": "Dave6767", "communityvisibilitystate": 2, "avatarfull": AVATAR_URL}
    session = FakeSession({SteamAccountClient.PLAYER_SUMMARIES_URL: {"response": {"players": [player]}}})

    assert _client(session).fetch_profile(STEAM_ID) == AccountProfile(STEAM_ID, "Dave6767", None, AVATAR_URL)


def test_the_profile_page_comes_from_its_own_client():
    session = FakeSession()

    assert _client(session).fetch_profile_page(STEAM_ID) == ProfilePage(public=True, shows_games=False)
    assert session.calls == []


@pytest.mark.parametrize("avatar", [{}, {"avatarfull": ""}])
def test_fetch_profile_without_avatar(avatar: dict[str, str]):
    player = {"steamid": STEAM_ID, "personaname": "Dave6767", "communityvisibilitystate": 3, **avatar}
    session = FakeSession({SteamAccountClient.PLAYER_SUMMARIES_URL: {"response": {"players": [player]}}})

    assert _client(session).fetch_profile(STEAM_ID).avatar_url is None


def test_unknown_account_raises():
    session = FakeSession({SteamAccountClient.PLAYER_SUMMARIES_URL: {"response": {"players": []}}})

    with pytest.raises(AccountNotFoundError, match=STEAM_ID):
        _client(session).fetch_profile(STEAM_ID)


def test_fetch_owned_games():
    session = FakeSession()

    assert _client(session).fetch_owned_games(STEAM_ID) == (OwnedGameEntry(620, 1752, True), OwnedGameEntry(4000, 0, False))
    [(url, params)] = session.calls
    assert url == SteamAccountClient.OWNED_GAMES_URL
    assert (params["include_played_free_games"], params["include_appinfo"]) == (1, 1)


def test_empty_library_is_not_hidden():
    session = FakeSession({SteamAccountClient.OWNED_GAMES_URL: {"response": {"game_count": 0}}})

    assert _client(session).fetch_owned_games(STEAM_ID) == ()


def test_hidden_games_raise():
    # What Steam answers for a private profile or a private game list
    session = FakeSession({SteamAccountClient.OWNED_GAMES_URL: {"response": {}}})

    with pytest.raises(GamesHiddenError):
        _client(session).fetch_owned_games(STEAM_ID)


def test_fetch_unlocked_achievements_returns_only_unlocked_ones():
    session = FakeSession()

    unlocks = _client(session).fetch_unlocked_achievements(STEAM_ID, 620)

    assert unlocks == (
        AchievementUnlock("ACH.SURVIVE_CONTAINER_RIDE", datetime(2017, 6, 24, 16, 11, 21, tzinfo=UTC)),
        AchievementUnlock("ACH.OLD", None),  # Steam has no time for it
    )
    assert session.calls == [(SteamAccountClient.PLAYER_ACHIEVEMENTS_URL, {"steamid": STEAM_ID, "appid": 620})]


def test_game_without_achievements_has_no_unlocks():
    data = {"playerstats": {"steamID": STEAM_ID, "gameName": "Dota 2", "success": True}}
    session = FakeSession({SteamAccountClient.PLAYER_ACHIEVEMENTS_URL: data})

    assert _client(session).fetch_unlocked_achievements(STEAM_ID, 570) == ()


@pytest.mark.parametrize(
    ("url", "data"),
    [
        (SteamAccountClient.PLAYER_SUMMARIES_URL, {"response": {"players": [{"steamid": STEAM_ID}]}}),
        (SteamAccountClient.OWNED_GAMES_URL, {"response": {"game_count": 1, "games": [{"appid": 620}]}}),
        (SteamAccountClient.PLAYER_ACHIEVEMENTS_URL, {"playerstats": {"success": False, "error": "x"}}),
        (SteamAccountClient.PLAYER_ACHIEVEMENTS_URL, {"playerstats": {"success": True, "achievements": [{"apiname": "A"}]}}),
        (
            SteamAccountClient.PLAYER_ACHIEVEMENTS_URL,  # timestamp out of range
            {"playerstats": {"success": True, "achievements": [{"apiname": "A", "achieved": 1, "unlocktime": 10**20}]}},
        ),
    ],
)
def test_unexpected_format_raises(url: str, data: dict[str, Any]):
    client = _client(FakeSession({url: data}))
    fetch = {
        SteamAccountClient.PLAYER_SUMMARIES_URL: lambda: client.fetch_profile(STEAM_ID),
        SteamAccountClient.OWNED_GAMES_URL: lambda: client.fetch_owned_games(STEAM_ID),
        SteamAccountClient.PLAYER_ACHIEVEMENTS_URL: lambda: client.fetch_unlocked_achievements(STEAM_ID, 620),
    }[url]

    with pytest.raises(SteamApiError, match="Unexpected"):
        fetch()


class FailingSession(FakeSession):
    """Raises like requests does: with the status in the response and the full URL in the message."""

    def __init__(self, status: int = 400) -> None:
        super().__init__()
        self.status = status

    def get(self, url: str, params: dict[str, Any], headers: dict[str, str], timeout: float) -> FakeResponse:
        query = "&".join(f"{name}={value}" for name, value in params.items())
        response = requests.Response()
        response.status_code = self.status
        raise requests.HTTPError(f"{self.status} Client Error for url: {url}?{query}", response=response)


def test_request_errors_do_not_contain_the_key():
    with pytest.raises(SteamApiError) as excinfo:
        _client(FailingSession()).fetch_unlocked_achievements(STEAM_ID, 1222670)

    assert API_KEY not in str(excinfo.value)
    assert API_KEY not in str(excinfo.value.__cause__)
    assert excinfo.value.status_code == 400


def test_forbidden_achievements_are_hidden():
    # Real answer for a private profile, also for the owner of the key: 403 {"playerstats": {"error": "Profile is not public"}}
    with pytest.raises(AchievementsHiddenError, match="220") as excinfo:
        _client(FailingSession(403)).fetch_unlocked_achievements(STEAM_ID, 220)

    assert excinfo.value.status_code == 403


@pytest.mark.parametrize("status", [400, 429, 500])
def test_other_error_statuses_stay_steam_api_errors(status: int):
    with pytest.raises(SteamApiError) as excinfo:
        _client(FailingSession(status)).fetch_unlocked_achievements(STEAM_ID, 220)

    assert not isinstance(excinfo.value, AchievementsHiddenError)
    assert excinfo.value.status_code == status


class ProbeSession(FakeSession):
    """GetPlayerAchievements answers per app: 200, or an error status like Steam's (400 no stats, 403 hidden)."""

    def __init__(self, statuses: dict[int, int]) -> None:
        super().__init__()
        self.statuses = statuses

    def get(self, url: str, params: dict[str, Any], headers: dict[str, str], timeout: float) -> FakeResponse:
        status = self.statuses[params["appid"]]
        if status == 200:
            return super().get(url, params, headers, timeout)
        self.calls.append((url, params))
        response = requests.Response()
        response.status_code = status
        raise requests.HTTPError(f"{status} Client Error", response=response)

    @property
    def asked(self) -> list[int]:
        return [params["appid"] for _, params in self.calls]


TF2 = SteamAccountClient.FALLBACK_PROBE_APP
# Most played first: 30, 20, 10; 50 has no stats
GAMES = (
    OwnedGameEntry(10, 100, True),
    OwnedGameEntry(20, 200, True),
    OwnedGameEntry(30, 300, True),
    OwnedGameEntry(40, 50, True),
    OwnedGameEntry(50, 900, False),
)


@pytest.mark.parametrize(
    ("statuses", "expected", "asked"),
    [
        ({30: 200}, True, [30]),
        ({30: 400, 20: 200}, True, [30, 20]),
        ({30: 403, TF2: 403}, False, [30, TF2]),
        ({30: 403, TF2: 200}, True, [30, TF2]),  # only the one game is private
        ({30: 400, 20: 400, 10: 400, TF2: 200}, True, [30, 20, 10, TF2]),  # at most three candidates
        ({30: 400, 20: 400, 10: 400, TF2: 400}, None, [30, 20, 10, TF2]),
    ],
)
def test_probe_for_the_game_details(statuses: dict[int, int], expected: Optional[bool], asked: list[int]):
    session = ProbeSession(statuses)

    assert _client(session).game_details_public(STEAM_ID, GAMES) == expected
    assert session.asked == asked


def test_probe_without_candidates_asks_the_fallback_at_once():
    session = ProbeSession({TF2: 403})

    assert _client(session).game_details_public(STEAM_ID, (OwnedGameEntry(50, 900, False),)) is False
    assert session.asked == [TF2]


def test_probe_asks_the_fallback_only_once():
    session = ProbeSession({TF2: 403})

    assert _client(session).game_details_public(STEAM_ID, (OwnedGameEntry(TF2, 900, True),)) is False
    assert session.asked == [TF2]


@pytest.mark.parametrize("status", [429, 500])
def test_probe_raises_for_other_errors(status: int):
    with pytest.raises(SteamApiError) as excinfo:
        _client(ProbeSession({30: status})).game_details_public(STEAM_ID, GAMES)

    assert excinfo.value.status_code == status
