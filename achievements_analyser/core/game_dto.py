"""Data classes passed between the layers (docs/conventions.md §4).

They know neither Steam's JSON format nor the database models.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from achievements_analyser.core.game_enums import AppType, Language, SkipReason


@dataclass(slots=True, frozen=True)
class GameText:
    name: str
    short_description: Optional[str]  # None: old games (e.g. Portal) have none in the store


@dataclass(slots=True, frozen=True)
class StoreItem:
    """What the Steam store tells us about a game, in all supported languages."""

    app_id: int
    app_type: AppType
    # While a game is in early access, this is the start of early access; after the full release it is
    # the full release. None if Steam has no date (e.g. SteamVR).
    release_date: Optional[datetime]
    # Only after an early access ended: its start. Missing for some older games (e.g. Baldur's Gate 3).
    original_release_date: Optional[datetime]
    is_early_access: bool
    # Full URL of the store header (460x215). A new picture gets a new path (newer games) or at least a new "?t=",
    # unlike the URL built from the app id alone, which may still show an old picture. None if the store has none.
    header_url: Optional[str]
    texts: Mapping[Language, GameText]
    # By app id, only of the DLCs that were asked for and have a date
    dlc_release_dates: Mapping[int, datetime]


@dataclass(slots=True, frozen=True)
class SkippedApp:
    """An app the game import does not store, and why. Kept so it is not fetched again on every sync."""

    app_id: int
    reason: SkipReason
    # Steam's name of the unsupported type (e.g. "advertising"), or the name a hidden store item still has
    detail: Optional[str]
    # From the achievement schema, fetched before the store
    achievement_count: int


@dataclass(slots=True, frozen=True)
class AchievementText:
    display_name: str
    description: str


@dataclass(slots=True, frozen=True)
class AchievementSetSchema:
    """A group of achievements: default set (set_id 0, no group, no name), one DLC or a category within the base game.

    Details in `AchievementSet` (database/models/game_models.py).
    """

    set_id: int
    dlc_app_id: Optional[int]  # None for default set and categories of the base game
    display_order: int  # Steam's "order"; sort by (display_order, set_id), ties are common
    archived: bool
    names: Mapping[Language, str]  # "" for default set


@dataclass(slots=True, frozen=True)
class AchievementSchema:
    api_name: str
    set_id: int
    hidden: bool
    archived: bool
    icon_url: str
    icon_gray_url: str
    global_percent: float
    display_order: int  # position in Steam's list of the game's achievements, from 0 (see Achievement)
    internal_key: int  # Steam's number of the achievement within the game (see Achievement)
    texts: Mapping[Language, AchievementText]


@dataclass(slots=True, frozen=True)
class GameSchema:
    """Everything Steam tells us about the achievements of one game, in all supported languages.

    Many games without achievements (e.g. RimWorld) have no schema at all: then schema_version and schema_hash
    are None and there are neither sets nor achievements. A few (e.g. Dota 2) have a schema with an empty default set.
    """

    app_id: int
    schema_version: Optional[int]
    schema_hash: Optional[int]
    sets: tuple[AchievementSetSchema, ...]
    achievements: tuple[AchievementSchema, ...]


@dataclass(slots=True, frozen=True)
class SchemaState:
    """Identifies a version of a game's achievement schema. Equal state = same sets, texts and achievements.

    Both None: Steam has no schema for the game (see GameSchema).
    """

    schema_version: Optional[int]
    schema_hash: Optional[int]
