"""Client for the player account parts of the Steam Web API (needs an API key)."""

import re
from datetime import UTC, datetime
from typing import Any, Final, Optional

import requests

from achievements_analyser.core.account_dto import AccountProfile, AchievementUnlock, OwnedGameEntry, ProfilePage
from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.platform_api import (
    AccountNotFoundError,
    AchievementsHiddenError,
    GamesHiddenError,
    InvalidAccountRefError,
)
from achievements_analyser.core.rate_limit import RateLimiter
from achievements_analyser.crawler.steam_http import SteamApiError, SteamHttp
from achievements_analyser.crawler.steam_profile_page_client import SteamProfilePageClient


class SteamAccountClient(SteamHttp):
    """PlayerAccountApi for Steam."""

    RESOLVE_VANITY_URL: Final = "https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1/"
    PLAYER_SUMMARIES_URL: Final = "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/"
    OWNED_GAMES_URL: Final = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"
    PLAYER_ACHIEVEMENTS_URL: Final = "https://api.steampowered.com/ISteamUserStats/GetPlayerAchievements/v1/"
    # Steam takes the key as header too, so it never is part of a URL
    API_KEY_HEADER: Final = "x-webapi-key"
    HIDDEN_STATUS: Final = 403  # GetPlayerAchievements for achievements Steam does not show
    NO_STATS_STATUS: Final = 400  # GetPlayerAchievements for an app without stats
    # Owned games with stats asked for in game_details_public, most played first
    PROBE_CANDIDATES: Final = 3
    # Free with stats; on a public profile Steam answers 200 even if the account does not own it (2026-12-08)
    FALLBACK_PROBE_APP: Final = 440  # Team Fortress 2
    PROBE_CALLS: Final = PROBE_CANDIDATES + 1  # at most, in game_details_public

    # Universe "public", type "individual", instance 1; the lower 32 bits are the account number
    FIRST_STEAM_ID: Final = 0x0110000100000000
    LAST_STEAM_ID: Final = FIRST_STEAM_ID + 0xFFFFFFFF
    # [0-9], because \d also matches other Unicode digits
    STEAM_ID: Final = re.compile(r"[0-9]{17}")
    PROFILE_URL: Final = re.compile(r"(?:https?://)?steamcommunity\.com/profiles/([0-9]{17})/?")
    VANITY_URL: Final = re.compile(r"(?:https?://)?steamcommunity\.com/id/([A-Za-z0-9_-]+)/?")
    VANITY_FOUND: Final = 1  # "success" of ResolveVanityURL; unknown names get 42

    def __init__(
        self, session: requests.Session, limiter: RateLimiter, api_key: str, profile_pages: SteamProfilePageClient
    ) -> None:
        super().__init__(session, limiter)
        self._api_key = api_key
        self._profile_pages = profile_pages

    @property
    def platform(self) -> Platform:
        return Platform.STEAM

    def resolve_account_id(self, ref: str) -> str:
        """SteamID64 for a SteamID64, a /profiles/<id> URL or a custom /id/<name> URL.

        Raises InvalidAccountRefError if `ref` is none of these, AccountNotFoundError for an unknown custom URL.
        """
        ref = ref.strip()
        if self.STEAM_ID.fullmatch(ref):
            steam_id = ref
        elif match := self.PROFILE_URL.fullmatch(ref):
            steam_id = match.group(1)
        elif match := self.VANITY_URL.fullmatch(ref):
            return self._resolve_vanity(match.group(1))
        else:
            raise InvalidAccountRefError(f"Not a SteamID64 or Steam profile URL: {ref!r}")
        if not self.FIRST_STEAM_ID <= int(steam_id) <= self.LAST_STEAM_ID:
            raise InvalidAccountRefError(f"Not a SteamID64 of a player: {ref!r}")
        return steam_id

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
                # Only in the answer for profiles Steam shows publicly, so missing is a valid answer
                last_logoff=self._timestamp(player.get("lastlogoff", 0)),
                # 184x184, the largest size; Steam gives a default picture to players without one
                avatar_url=player.get("avatarfull") or None,
            )
        except self.FORMAT_ERRORS as error:
            raise SteamApiError(f"Unexpected profile response format for account {external_id}: {error!r}") from error

    def fetch_profile_page(self, external_id: str) -> ProfilePage:
        return self._profile_pages.fetch_profile_page(external_id)

    def fetch_owned_games(self, external_id: str) -> tuple[OwnedGameEntry, ...]:
        """All games of the account, free games that were played included. Raises GamesHiddenError if hidden."""
        # With the app info, for has_community_visible_stats
        data = self._get_keyed(
            self.OWNED_GAMES_URL, {"steamid": external_id, "include_appinfo": 1, "include_played_free_games": 1}
        )
        try:
            response = data["response"]
            # Hidden game details give an empty response; an empty library gives game_count 0 without "games"
            if "game_count" not in response:
                raise GamesHiddenError(f"Account {external_id} hides its games")
            return tuple(
                OwnedGameEntry(
                    app_id=game["appid"],
                    playtime_minutes=game["playtime_forever"],
                    # Only in the answer if true
                    has_stats=game.get("has_community_visible_stats", False) is True,
                )
                for game in response.get("games", [])
            )
        except self.FORMAT_ERRORS as error:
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
        except self.FORMAT_ERRORS as error:
            raise SteamApiError(
                f"Unexpected achievements response format for account {external_id}, app {app_id}: {error!r}"
            ) from error

    def game_details_public(self, external_id: str, games: tuple[OwnedGameEntry, ...]) -> Optional[bool]:
        """Asks for the unlocks of the most played games with stats, then of FALLBACK_PROBE_APP.

        An app without stats tells nothing, so the next one is asked. A hidden one may be a single private game,
        so the fallback has the last word. Raises SteamApiError for any other failure.
        """
        with_stats = sorted((game for game in games if game.has_stats), key=lambda game: (-game.playtime_minutes, game.app_id))
        for game in with_stats[: self.PROBE_CANDIDATES]:
            shown = self._probe(external_id, game.app_id)
            if shown:
                return True
            if shown is False:
                if game.app_id == self.FALLBACK_PROBE_APP:
                    return False
                break
        return self._probe(external_id, self.FALLBACK_PROBE_APP)

    def _probe(self, external_id: str, app_id: int) -> Optional[bool]:
        """None for an app without stats."""
        try:
            self.fetch_unlocked_achievements(external_id, app_id)
        except AchievementsHiddenError:
            return False
        except SteamApiError as error:
            if error.status_code == self.NO_STATS_STATUS:
                return None
            raise
        return True

    def _resolve_vanity(self, vanity: str) -> str:
        data = self._get_keyed(self.RESOLVE_VANITY_URL, {"vanityurl": vanity})
        try:
            response = data["response"]
            if response["success"] != self.VANITY_FOUND:
                raise AccountNotFoundError(f"Steam has no account with the custom URL {vanity!r}")
            return response["steamid"]
        except self.FORMAT_ERRORS as error:
            raise SteamApiError(f"Unexpected vanity response format for {vanity!r}: {error!r}") from error

    def _get_keyed(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        return self._get_json(url, params, {self.API_KEY_HEADER: self._api_key})

    @staticmethod
    def _timestamp(value: int) -> Optional[datetime]:
        # Steam sends Unix time, or 0 without one; why some unlocks have none is unknown
        return datetime.fromtimestamp(value, UTC) if value else None
