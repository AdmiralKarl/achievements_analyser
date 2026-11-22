"""Client for the official Steam Web API."""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Final, Optional, Protocol

import requests

from achievements_analyser.game_dto import (
    AchievementSchema,
    AchievementSetSchema,
    AchievementText,
    GameSchema,
    GameText,
    StoreItem,
)
from achievements_analyser.game_enums import AppType, Language

class SteamApiError(Exception):
    """A request to the Steam Web API failed. The message never contains the API key."""


class UnknownAppError(SteamApiError):
    """Steam has no achievement schema for this app id, i.e. the app does not exist.

    Every real app has one, even without achievements (e.g. Dota 2); unknown ids get an empty response.
    """


class UnsupportedAppTypeError(SteamApiError):
    """The app is of a kind this project does not store (e.g. a soundtrack or a DLC), see AppType."""


class StoreItemUnavailableError(SteamApiError):
    """The Steam store has no visible entry for this app, although it may have achievements."""


class SteamClient(Protocol):
    """What the rest of the project needs from Steam. SteamApiClient is the real implementation."""

    def fetch_game_achievements(self, app_id: int, language: Language) -> GameSchema:
        """The texts (set names, achievement names and descriptions) contain only the requested language.

        Raises UnknownAppError if the app does not exist, SteamApiError for any other failure
        (including a response that does not have the expected format).
        """
        ...

    def fetch_store_item(self, app_id: int, language: Language) -> StoreItem:
        """Store data of an app. The texts (name, short description) contain only the requested language.

        Raises StoreItemUnavailableError if the store has no visible entry, UnsupportedAppTypeError for a kind of
        app the project does not store, SteamApiError for any other failure.
        """
        ...


class SteamApiClient:
    GAME_ACHIEVEMENTS_URL: Final = "https://api.steampowered.com/IPlayerService/GetGameAchievements/v1/"
    ICON_URL_FORMAT: Final = "https://shared.akamai.steamstatic.com/community_assets/images/apps/{app_id}/{icon}"
    STORE_ITEMS_URL: Final = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
    # GetItems answers with nothing at all without a country. The country only decides visibility, not the
    # language: in Germany e.g. Dying Light (239140) is hidden, in the US it is not.
    STORE_COUNTRY: Final = "US"
    # Steam's EStoreAppType numbers. Every known number is in exactly one of the two mappings, so a number
    # Steam adds later is reported as a format change instead of being silently treated as unsupported.
    APP_TYPES: Final[Mapping[int, AppType]] = MappingProxyType({
        0: AppType.GAME,
        1: AppType.DEMO,
        2: AppType.MOD,
        6: AppType.SOFTWARE,
        12: AppType.BETA,
    })
    UNSUPPORTED_APP_TYPES: Final[Mapping[int, str]] = MappingProxyType({
        3: "movie",
        4: "dlc",
        5: "guide",
        7: "video",
        8: "series",
        9: "episode",
        10: "hardware",
        11: "music",
        13: "tool",
        14: "advertising",
    })
    STORE_ITEM_FOUND: Final = 1  # "success" of a store item; unknown or hidden apps get 15
    TIMEOUT: Final = 10
    
    def __init__(self, session: requests.Session) -> None:
        self._session = session

    def fetch_game_achievements(self, app_id: int, language: Language) -> GameSchema:
        """All achievements of a game with sets (base game / DLC) and global unlock percentage.

        Uses IPlayerService/GetGameAchievements, which needs no API key. The texts contain only `language`.
        """
        data = self._get_json(self.GAME_ACHIEVEMENTS_URL, {"appid": app_id, "language": language})
        response = data.get("response", {})
        if "schema_version" not in response:
            raise UnknownAppError(f"Steam has no achievement schema for app {app_id}")
        return self._parse_game_achievements(app_id, language, response)

    def fetch_store_item(self, app_id: int, language: Language) -> StoreItem:
        """Name, short description, type and release dates over IStoreBrowseService/GetItems (no API key needed)."""
        request = {
            "ids": [{"appid": app_id}],
            "context": {"language": language, "country_code": self.STORE_COUNTRY},
            "data_request": {"include_basic_info": True, "include_release": True},
        }
        data = self._get_json(self.STORE_ITEMS_URL, {"input_json": json.dumps(request)})
        return self._parse_store_item(app_id, language, data)

    def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        # The API key is part of the request URL, and requests puts that URL into its error messages
        # (HTTP errors as well as connection errors). So every requests error is replaced by a
        # SteamApiError with the key masked. It is raised outside the except block on purpose: that
        # way the original exception is not attached as __context__ and cannot leak the key in a traceback.
        try:
            response = self._session.get(url, params=params, timeout=self.TIMEOUT)
            response.raise_for_status()
        except requests.RequestException as error:
            message = self._redact_key(str(error), params)
        else:
            return response.json()
        raise SteamApiError(message)
    
    @staticmethod
    def _redact_key(text: str, params: dict[str, Any]) -> str:
        key = params.get("key")
        return text.replace(key, "***") if key else text

    @classmethod
    def _parse_game_achievements(cls, app_id: int, language: Language, response: dict[str, Any]) -> GameSchema:
        """Strict on purpose: no default values, so a change of Steam's format fails loudly
        instead of silently storing wrong data (e.g. every achievement in the base game set).
        """
        try:
            schema = cls._build_game_schema(app_id, language, response)
        except (KeyError, TypeError, ValueError) as error:
            raise SteamApiError(f"Unexpected response format for app {app_id}: {error!r}") from error

        listed_sets = {achievement_set.set_id for achievement_set in schema.sets}
        unlisted_sets = {achievement.set_id for achievement in schema.achievements} - listed_sets
        if unlisted_sets:
            raise SteamApiError(f"Achievements of app {app_id} reference sets Steam did not list: {sorted(unlisted_sets)}")
        return schema

    @classmethod
    def _build_game_schema(cls, app_id: int, language: Language, response: dict[str, Any]) -> GameSchema:
        sets = tuple(
            AchievementSetSchema(
                set_id=group["groupid"],
                dlc_app_id=group["dlcappid"] or None,  # Steam sends 0 for the base game
                archived=group["archived"],
                names={language: group["localized_name"]},
            )
            for group in response["groups"]
        )
        achievements = tuple(
            AchievementSchema(
                api_name=entry["internal_name"],
                set_id=entry["groupid"],
                hidden=entry["hidden"],
                archived=entry["archived"],
                icon_url=cls._icon_url(app_id, entry["icon"]),
                icon_gray_url=cls._icon_url(app_id, entry["icon_gray"]),
                # Steam sends the percentage as a string, e.g. "61.5"
                global_percent=float(entry["player_percent_unlocked"]),
                texts={language: AchievementText(display_name=entry["localized_name"], description=entry["localized_desc"])},
            )
            # The only optional key: games without achievements (e.g. Dota 2) have no "achievements" at all
            for entry in response.get("achievements", [])
        )
        return GameSchema(
            app_id=app_id,
            schema_version=response["schema_version"],
            schema_hash=response["schema_hash"],
            sets=sets,
            achievements=achievements,
        )

    @classmethod
    def _parse_store_item(cls, app_id: int, language: Language, data: dict[str, Any]) -> StoreItem:
        try:
            [item] = data["response"]["store_items"]
            if item["id"] != app_id:
                raise ValueError(f"store item for app {item['id']}")
            if item["success"] != cls.STORE_ITEM_FOUND or not item["visible"]:
                raise StoreItemUnavailableError(f"The Steam store has no visible entry for app {app_id}")
            return cls._build_store_item(app_id, language, item)
        except (KeyError, TypeError, ValueError) as error:
            raise SteamApiError(f"Unexpected store response format for app {app_id}: {error!r}") from error

    @classmethod
    def _app_type(cls, app_id: int, number: int) -> AppType:
        if number in cls.UNSUPPORTED_APP_TYPES:
            raise UnsupportedAppTypeError(f"App {app_id} is of type {cls.UNSUPPORTED_APP_TYPES[number]}, which is not stored")
        return cls.APP_TYPES[number]

    @classmethod
    def _build_store_item(cls, app_id: int, language: Language, item: dict[str, Any]) -> StoreItem:
        # Unlike the achievement fields, these are left out by Steam when they are empty
        # (Portal has no short description, SteamVR no release date), so missing is a valid answer.
        release = item.get("release", {})
        short_description = item.get("basic_info", {}).get("short_description") or None
        return StoreItem(
            app_id=app_id,
            app_type=cls._app_type(app_id, item["type"]),
            release_date=cls._timestamp(release.get("steam_release_date")),
            original_release_date=cls._timestamp(release.get("original_steam_release_date")),
            is_early_access=release.get("is_early_access", False),
            texts={language: GameText(name=item["name"], short_description=short_description)},
        )

    @staticmethod
    def _timestamp(value: Optional[int]) -> Optional[datetime]:
        # Steam sends Unix time; 0 means "no date"
        return datetime.fromtimestamp(value, UTC) if value else None

    @classmethod
    def _icon_url(cls, app_id: int, icon: str) -> str:
        return cls.ICON_URL_FORMAT.format(app_id=app_id, icon=icon)
