"""Client for the game data parts of the Steam Web API: achievement schema and store data (no API key needed)."""

import json
import logging
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Final, Optional

from achievements_analyser.core.game_dto import (
    AchievementSchema,
    AchievementSetSchema,
    AchievementText,
    GameSchema,
    GameText,
    StoreItem,
)
from achievements_analyser.core.game_enums import AppType, Language
from achievements_analyser.core.platform_api import StoreItemUnavailableError, UnsupportedAppTypeError
from achievements_analyser.crawler.steam_http import SteamApiError, SteamHttp

logger = logging.getLogger(__name__)

class SteamGameClient(SteamHttp):
    """GameDataApi for Steam: achievement schema and store data. Needs no API key."""

    GAME_ACHIEVEMENTS_URL: Final = "https://api.steampowered.com/IPlayerService/GetGameAchievements/v1/"
    ICON_URL_FORMAT: Final = "https://shared.akamai.steamstatic.com/community_assets/images/apps/{app_id}/{icon}"
    STORE_ITEMS_URL: Final = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
    # Base of the store's "asset_url_format", the same as STORE_ITEM_BASE_URL in the config of Steam's own pages
    STORE_ASSET_BASE_URL: Final = "https://shared.fastly.steamstatic.com/store_item_assets/"
    STORE_ASSET_FILENAME: Final = "${FILENAME}"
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

    def fetch_game_achievements(self, app_id: int, language: Language) -> GameSchema:
        """All achievements of a game with sets (DLCs or categories) and global unlock percentage.

        Uses IPlayerService/GetGameAchievements, which needs no API key. The texts contain only `language`.
        """
        data = self._get_json(self.GAME_ACHIEVEMENTS_URL, {"appid": app_id, "language": language})
        response = data.get("response")
        if not isinstance(response, dict):
            # A game without schema has an empty response; none at all is a format change
            raise SteamApiError(f"Unexpected response format for app {app_id}: no response object")
        if not response:
            # No schema: many games without achievements (e.g. RimWorld), and apps that do not exist
            return GameSchema(app_id=app_id, schema_version=None, schema_hash=None, sets=(), achievements=())
        return self._parse_game_achievements(app_id, language, response)

    def fetch_store_item(self, app_id: int, language: Language, dlc_app_ids: Collection[int] = ()) -> StoreItem:
        """Name, short description, type, release dates and header over IStoreBrowseService/GetItems (no API key needed)."""
        data = self._get_store_items([app_id, *dlc_app_ids], language)
        try:
            items = self._items_by_app(data)
            store_item = self._parse_store_item(app_id, language, items[app_id])
            return replace(store_item, dlc_release_dates=self._release_dates(items, dlc_app_ids))
        except self.FORMAT_ERRORS as error:
            raise SteamApiError(f"Unexpected store response format for app {app_id}: {error!r}") from error

    def _get_store_items(self, app_ids: Sequence[int], language: Language) -> dict[str, Any]:
        """One call for all apps; Steam answered 200 at once (tried 2026-12-23)."""
        request = {
            "ids": [{"appid": app_id} for app_id in app_ids],
            "context": {"language": language, "country_code": self.STORE_COUNTRY},
            "data_request": {"include_basic_info": True, "include_release": True, "include_assets": True},
        }
        return self._get_json(self.STORE_ITEMS_URL, {"input_json": json.dumps(request)})

    @staticmethod
    def _items_by_app(data: dict[str, Any]) -> dict[int, dict[str, Any]]:
        """By "id", the requested app: "appid" is 0 for an app the store does not know."""
        return {item["id"]: item for item in data["response"]["store_items"]}

    @classmethod
    def _release_dates(cls, items: Mapping[int, dict[str, Any]], app_ids: Collection[int]) -> dict[int, datetime]:
        """Only the apps with a date: a DLC may be hidden or gone from the store, which must not fail the game."""
        dates: dict[int, datetime] = {}
        for app_id in app_ids:
            # Null for an app the store does not know
            release = items.get(app_id, {}).get("release") or {}
            date = cls._timestamp(release.get("steam_release_date"))
            if date is not None:
                dates[app_id] = date
        return dates

    @classmethod
    def _parse_game_achievements(cls, app_id: int, language: Language, response: dict[str, Any]) -> GameSchema:
        """Strict on purpose: no default values, so a change of Steam's format fails loudly
        instead of silently storing wrong data (e.g. every achievement in default set).
        The only exceptions are keys Steam is known to leave out when they are empty: the list of
        achievements and an achievement's description.
        """
        try:
            schema = cls._build_game_schema(app_id, language, response)
            cls._warn_about_hidden_sets(app_id, response["groups"])
        except cls.FORMAT_ERRORS as error:
            raise SteamApiError(f"Unexpected response format for app {app_id}: {error!r}") from error

        listed_sets = {achievement_set.set_id for achievement_set in schema.sets}
        unlisted_sets = {achievement.set_id for achievement in schema.achievements} - listed_sets
        if unlisted_sets:
            raise SteamApiError(f"Achievements of app {app_id} reference sets Steam did not list: {sorted(unlisted_sets)}")
        return schema

    @staticmethod
    def _warn_about_hidden_sets(app_id: int, groups: list[dict[str, Any]]) -> None:
        """Hidden sets are stored like any other; none has been seen yet, so first find out whether they occur."""
        for group in groups:
            if not group["ispublic"] or group["developeronly"]:
                logger.warning(
                    "Game %s, set %s: not public (ispublic=%s, developeronly=%s), stored anyway",
                    app_id,
                    group["groupid"],
                    group["ispublic"],
                    group["developeronly"],
                )

    @classmethod
    def _build_game_schema(cls, app_id: int, language: Language, response: dict[str, Any]) -> GameSchema:
        sets = tuple(
            AchievementSetSchema(
                set_id=group["groupid"],
                dlc_app_id=group["dlcappid"] or None,  # Steam sends 0 for default set and categories
                display_order=group["order"],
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
                # Steam sends no order per achievement; the list itself is in the developer's order
                display_order=position,
                internal_key=entry["internal_key"],
                # Left out by Steam for an empty description (Planet Coaster: 19 of 22 achievements), like empty store fields
                texts={language: AchievementText(display_name=entry["localized_name"], description=entry.get("localized_desc", ""))},
            )
            # Games without achievements (e.g. Dota 2) have no "achievements" at all
            for position, entry in enumerate(response.get("achievements", []))
        )
        return GameSchema(
            app_id=app_id,
            schema_version=response["schema_version"],
            schema_hash=response["schema_hash"],
            sets=sets,
            achievements=achievements,
        )

    @classmethod
    def _parse_store_item(cls, app_id: int, language: Language, item: dict[str, Any]) -> StoreItem:
        if item["success"] != cls.STORE_ITEM_FOUND or not item["visible"]:
            raise StoreItemUnavailableError(app_id, item.get("name") or None)
        return cls._build_store_item(app_id, language, item)

    @classmethod
    def _app_type(cls, app_id: int, number: int) -> AppType:
        if number in cls.UNSUPPORTED_APP_TYPES:
            raise UnsupportedAppTypeError(app_id, cls.UNSUPPORTED_APP_TYPES[number])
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
            header_url=cls._asset_url(item.get("assets", {}), "header"),
            texts={language: GameText(name=item["name"], short_description=short_description)},
            dlc_release_dates={},
        )

    @classmethod
    def _asset_url(cls, assets: dict[str, Any], name: str) -> Optional[str]:
        """E.g. format "steam/apps/620/${FILENAME}?t=1790187113" and header "faffc0…/header.jpg"."""
        url_format, filename = assets.get("asset_url_format"), assets.get(name)
        if not url_format or not filename:
            return None
        return cls.STORE_ASSET_BASE_URL + url_format.replace(cls.STORE_ASSET_FILENAME, filename)

    @staticmethod
    def _timestamp(value: Optional[int]) -> Optional[datetime]:
        # Steam sends Unix time; 0 means "no date"
        return datetime.fromtimestamp(value, UTC) if value else None

    @classmethod
    def _icon_url(cls, app_id: int, icon: str) -> str:
        return cls.ICON_URL_FORMAT.format(app_id=app_id, icon=icon)
