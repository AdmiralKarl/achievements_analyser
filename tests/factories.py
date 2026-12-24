"""Factories for DTOs and database models with neutral defaults.

A test names only the values it is about; everything else comes from here. A new required field is added
here once instead of in every test.
Parameters are explicit keywords instead of **overrides, so Pyright checks every call.
"""

from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Final, Optional

from achievements_analyser.core.game_dto import (
    AchievementSchema,
    AchievementSetSchema,
    AchievementText,
    GameSchema,
    GameText,
    StoreItem,
)
from achievements_analyser.core.game_enums import AppType, Language
from achievements_analyser.database.models.game_models import (
    Achievement,
    AchievementSet,
    AchievementSetTranslation,
    AchievementTranslation,
    Game,
    GameTranslation,
)

APP_ID: Final = 1158310  # Crusader Kings III: has a default set and DLC sets

# --- DTOs (what the Steam clients return) ---


def make_set_schema(
    set_id: int = 0,
    *,
    dlc_app_id: Optional[int] = None,
    display_order: int = 0,
    archived: bool = False,
    names: Optional[Mapping[Language, str]] = None,
) -> AchievementSetSchema:
    """Without arguments: the default set, unnamed in English."""
    return AchievementSetSchema(
        set_id=set_id,
        dlc_app_id=dlc_app_id,
        display_order=display_order,
        archived=archived,
        names={Language.ENGLISH: ""} if names is None else names,
    )


def make_achievement_schema(
    api_name: str,
    *,
    set_id: int = 0,
    hidden: bool = False,
    archived: bool = False,
    global_percent: float = 50.0,
    display_order: int = 0,
    internal_key: int = 1,
    texts: Optional[Mapping[Language, AchievementText]] = None,
) -> AchievementSchema:
    return AchievementSchema(
        api_name=api_name,
        set_id=set_id,
        hidden=hidden,
        archived=archived,
        icon_url=f"{api_name}.jpg",
        icon_gray_url=f"{api_name}_gray.jpg",
        global_percent=global_percent,
        display_order=display_order,
        internal_key=internal_key,
        texts={Language.ENGLISH: AchievementText(api_name, "")} if texts is None else texts,
    )


def make_game_schema(
    *achievements: AchievementSchema,
    app_id: int = APP_ID,
    schema_version: int = 1,
    schema_hash: int = 1,
    sets: Optional[Iterable[AchievementSetSchema]] = None,
) -> GameSchema:
    """Without sets: only the default set."""
    return GameSchema(
        app_id=app_id,
        schema_version=schema_version,
        schema_hash=schema_hash,
        sets=(make_set_schema(),) if sets is None else tuple(sets),
        achievements=achievements,
    )


def make_game_without_schema(app_id: int = APP_ID) -> GameSchema:
    """What the Steam client returns for a game without achievement schema (e.g. RimWorld)."""
    return GameSchema(app_id=app_id, schema_version=None, schema_hash=None, sets=(), achievements=())


def make_store_item(
    app_id: int = APP_ID,
    *,
    app_type: AppType = AppType.GAME,
    release_date: Optional[datetime] = None,
    original_release_date: Optional[datetime] = None,
    is_early_access: bool = False,
    header_url: Optional[str] = None,
    texts: Optional[Mapping[Language, GameText]] = None,
    dlc_release_dates: Optional[Mapping[int, datetime]] = None,
) -> StoreItem:
    return StoreItem(
        app_id=app_id,
        app_type=app_type,
        release_date=release_date,
        original_release_date=original_release_date,
        is_early_access=is_early_access,
        header_url=header_url,
        texts={Language.ENGLISH: GameText(f"Game {app_id}", None)} if texts is None else texts,
        dlc_release_dates=dlc_release_dates or {},
    )


# --- Database models (for tests that write rows directly instead of through the repository) ---


def make_achievement(
    api_name: str,
    *,
    hidden: bool = False,
    archived: bool = False,
    global_percent: float = 50.0,
    display_order: Optional[int] = None,
    texts: Optional[Mapping[Language, AchievementText]] = None,
) -> Achievement:
    """Belongs to the set it is appended to; without texts it has no translations."""
    return Achievement(
        api_name=api_name,
        hidden=hidden,
        archived=archived,
        icon_url=f"{api_name}.jpg",
        icon_gray_url=f"{api_name}_gray.jpg",
        global_percent=global_percent,
        display_order=display_order,
        translations=[
            AchievementTranslation(language=language, display_name=text.display_name, description=text.description)
            for language, text in (texts or {}).items()
        ],
    )


def make_set(
    set_id: int = 0,
    *,
    dlc_app_id: Optional[int] = None,
    display_order: int = 0,
    archived: bool = False,
    names: Optional[Mapping[Language, str]] = None,
    achievements: Iterable[Achievement] = (),
) -> AchievementSet:
    """Without arguments: an empty default set without translations."""
    return AchievementSet(
        set_id=set_id,
        dlc_app_id=dlc_app_id,
        display_order=display_order,
        archived=archived,
        translations=[AchievementSetTranslation(language=language, name=name) for language, name in (names or {}).items()],
        achievements=list(achievements),
    )


def make_game(
    app_id: int = APP_ID,
    *,
    app_type: AppType = AppType.GAME,
    release_date: Optional[datetime] = None,
    is_early_access: bool = False,
    schema_version: int = 1,
    schema_hash: int = 1,
    header_url: Optional[str] = None,
    names: Optional[Mapping[Language, str]] = None,
    sets: Optional[Iterable[AchievementSet]] = None,
) -> Game:
    """Without sets: an empty default set."""
    return Game(
        app_id=app_id,
        app_type=app_type,
        release_date=release_date,
        original_release_date=None,
        is_early_access=is_early_access,
        schema_version=schema_version,
        schema_hash=schema_hash,
        header_url=header_url,
        translations=[GameTranslation(language=language, name=name, short_description=None) for language, name in (names or {}).items()],
        sets=[make_set()] if sets is None else list(sets),
    )
