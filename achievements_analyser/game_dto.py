"""Data classes passed between the layers (CONVENTIONS.md §4).

They know neither Steam's JSON format nor the database models.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Optional

from achievements_analyser.language import Language


@dataclass(slots=True, frozen=True)
class AchievementText:
    display_name: str
    description: str


@dataclass(slots=True, frozen=True)
class AchievementSetSchema:
    """Base game (set_id 0) or one DLC."""

    set_id: int
    dlc_app_id: Optional[int]  # None for the base game
    archived: bool
    names: Mapping[Language, str]  # "" for the base game


@dataclass(slots=True, frozen=True)
class AchievementSchema:
    api_name: str
    set_id: int
    hidden: bool
    archived: bool
    icon_url: str
    icon_gray_url: str
    global_percent: float
    texts: Mapping[Language, AchievementText]


@dataclass(slots=True, frozen=True)
class GameSchema:
    """Everything Steam tells us about the achievements of one game, in all supported languages."""

    app_id: int
    schema_version: int
    schema_hash: int
    sets: tuple[AchievementSetSchema, ...]
    achievements: tuple[AchievementSchema, ...]


@dataclass(slots=True, frozen=True)
class SchemaState:
    """Identifies a version of a game's achievement schema. Equal state = same sets, texts and achievements."""

    schema_version: int
    schema_hash: int
