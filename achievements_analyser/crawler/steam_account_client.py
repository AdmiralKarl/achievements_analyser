"""Client for the player account parts of the Steam Web API (needs an API key)."""

import re
from datetime import UTC, datetime
from enum import IntEnum
from typing import Any, Final, Optional

import requests

from achievements_analyser.account_dto import AccountProfile, AchievementUnlock, OwnedGameEntry
from achievements_analyser.crawler.steam_http import SteamApiError, SteamHttp
from achievements_analyser.game_enums import Platform


class AccountNotFoundError(SteamApiError):
    """Steam knows no account for this SteamID64 or custom profile URL."""


class GamesHiddenError(SteamApiError):
    """The account hides its game details (private profile or private game list)."""


class AchievementsHiddenError(SteamApiError):
    """Steam does not tell the account's achievements for this game (HTTP 403, "Profile is not public").

    Key endpoints see a profile like a stranger does: game details that are private or friends only hide the
    achievements, even from the owner of the API key (unlike GetOwnedGames, which shows the owner his games).
    On a public profile single games can be hidden too: games marked private in the library, games the account
    no longer owns, some adult games. A wrong API key gives 403 as well, but fails at fetch_profile already.
    """


class CommunityVisibility(IntEnum):
    """Steam's communityvisibilitystate of a profile. Only part of Steam's answer, not stored."""

    PRIVATE = 1
    FRIENDS_ONLY = 2
    PUBLIC = 3


class SteamAccountClient(SteamHttp):
    """PlayerAccountApi for Steam."""

    RESOLVE_VANITY_URL: Final = "https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1/"
    PLAYER_SUMMARIES_URL: Final = "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/"
    OWNED_GAMES_URL: Final = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"
    PLAYER_ACHIEVEMENTS_URL: Final = "https://api.steampowered.com/ISteamUserStats/GetPlayerAchievements/v1/"
    # Steam takes the key as header too, so it never is part of a URL
    API_KEY_HEADER: Final = "x-webapi-key"
    HIDDEN_STATUS: Final = 403  # GetPlayerAchievements for achievements Steam does not show

    STEAM_ID: Final = re.compile(r"7656119\d{10}")
    PROFILE_URL: Final = re.compile(r"(?:https?://)?steamcommunity\.com/profiles/(7656119\d{10})/?")
    VANITY_URL: Final = re.compile(r"(?:https?://)?steamcommunity\.com/id/([A-Za-z0-9_-]+)/?")
    VANITY_FOUND: Final = 1  # "success" of ResolveVanityURL; unknown names get 42

    def __init__(self, session: requests.Session, api_key: str) -> None:
        super().__init__(session)
        self._api_key = api_key

    @property
    def platform(self) -> Platform:
        return Platform.STEAM

    def resolve_account_id(self, ref: str) -> str:
        """SteamID64 for a SteamID64, a /profiles/<id> URL or a custom /id/<name> URL.

        Raises ValueError if `ref` is none of these, AccountNotFoundError for an unknown custom URL.
        """
        ref = ref.strip()
        if self.STEAM_ID.fullmatch(ref):
            return ref
        if match := self.PROFILE_URL.fullmatch(ref):
            return match.group(1)
        if match := self.VANITY_URL.fullmatch(ref):
            return self._resolve_vanity(match.group(1))
        raise ValueError(f"Not a SteamID64 or Steam profile URL: {ref!r}")

    def fetch_profile(self, external_id: str) -> AccountProfile:
        data = self._get_keyed(self.PLAYER_SUMMARIES_URL, {"steamids": external_id})
        try:
            players = data["response"]["players"]
            if not players:
                raise AccountNotFoundError(f"Steam has no account {external_id}")
            [player] = players
            return AccountProfile(
                external_id=player["steamid"],
                display_name=player["personaname"],
                # An unknown value raises ValueError, i.e. a format error, instead of being treated as private
                is_public=CommunityVisibility(player["communityvisibilitystate"]) is CommunityVisibility.PUBLIC,
                # Only in the answer for profiles Steam shows publicly, so missing is a valid answer
                last_logoff=self._timestamp(player.get("lastlogoff", 0)),
                # 184x184, the largest size; Steam gives a default picture to players without one
                avatar_url=player.get("avatarfull") or None,
            )
        except (KeyError, TypeError, ValueError) as error:
            raise SteamApiError(f"Unexpected profile response format for account {external_id}: {error!r}") from error

    def fetch_owned_games(self, external_id: str) -> tuple[OwnedGameEntry, ...]:
        """All games of the account, free games that were played included. Raises GamesHiddenError if hidden."""
        data = self._get_keyed(
            self.OWNED_GAMES_URL, {"steamid": external_id, "include_appinfo": 0, "include_played_free_games": 1}
        )
        try:
            response = data["response"]
            # Hidden game details give an empty response; an empty library gives game_count 0 without "games"
            if "game_count" not in response:
                raise GamesHiddenError(f"Account {external_id} hides its games")
            return tuple(
                OwnedGameEntry(app_id=game["appid"], playtime_minutes=game["playtime_forever"])
                for game in response.get("games", [])
            )
        except (KeyError, TypeError, ValueError) as error:
            raise SteamApiError(f"Unexpected owned games response format for account {external_id}: {error!r}") from error

    def fetch_unlocked_achievements(self, external_id: str, app_id: int) -> tuple[AchievementUnlock, ...]:
        """Only the achievements the account has unlocked. Steam answers HTTP 400 for apps without stats.

        Raises AchievementsHiddenError if Steam does not show them (private profile, private game).
        """
        try:
            data = self._get_keyed(self.PLAYER_ACHIEVEMENTS_URL, {"steamid": external_id, "appid": app_id})
        except SteamApiError as error:
            if error.status_code == self.HIDDEN_STATUS:
                raise AchievementsHiddenError(
                    f"Steam hides the achievements of account {external_id} for app {app_id}", error.status_code
                ) from error
            raise
        try:
            stats = data["playerstats"]
            if stats["success"] is not True:
                raise ValueError(f"success={stats['success']!r}")
            return tuple(
                AchievementUnlock(api_name=entry["apiname"], unlocked_at=self._timestamp(entry["unlocktime"]))
                # Missing for a game without achievements (e.g. Dota 2)
                for entry in stats.get("achievements", [])
                if entry["achieved"] == 1
            )
        except (KeyError, TypeError, ValueError) as error:
            raise SteamApiError(
                f"Unexpected achievements response format for account {external_id}, app {app_id}: {error!r}"
            ) from error

    def _resolve_vanity(self, vanity: str) -> str:
        data = self._get_keyed(self.RESOLVE_VANITY_URL, {"vanityurl": vanity})
        try:
            response = data["response"]
            if response["success"] != self.VANITY_FOUND:
                raise AccountNotFoundError(f"Steam has no account with the custom URL {vanity!r}")
            return response["steamid"]
        except (KeyError, TypeError) as error:
            raise SteamApiError(f"Unexpected vanity response format for {vanity!r}: {error!r}") from error

    def _get_keyed(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        return self._get_json(url, params, {self.API_KEY_HEADER: self._api_key})

    @staticmethod
    def _timestamp(value: int) -> Optional[datetime]:
        # Steam sends Unix time, or 0 without one; why some unlocks have none is unknown
        return datetime.fromtimestamp(value, UTC) if value else None
