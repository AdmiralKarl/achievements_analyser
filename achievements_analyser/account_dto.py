"""Data classes for player accounts, passed between the layers (CONVENTIONS.md §4).

Everything a task of the account sync returns is built from ints, strings and booleans only,
so a task queue can serialize it.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from achievements_analyser.game_enums import AchievementsStatus


@dataclass(slots=True, frozen=True)
class AccountProfile:
    external_id: str  # the platform's account id, for Steam the SteamID64 as text
    display_name: str  # chosen by the player on the platform, can change any time
    is_public: bool
    # When the player last went offline. While the player is online it is still the previous logoff.
    # None if the platform does not show it (Steam: only for public profiles).
    last_logoff: Optional[datetime]
    avatar_url: Optional[str]  # full URL of the profile picture, None if the platform gives none


@dataclass(slots=True, frozen=True)
class OwnedGameEntry:
    app_id: int
    playtime_minutes: int


@dataclass(slots=True, frozen=True)
class AchievementUnlock:
    api_name: str
    unlocked_at: Optional[datetime]  # None if the platform does not know when


@dataclass(slots=True, frozen=True)
class OwnedGameState:
    """What the database knows about a game of an account."""

    playtime_minutes: int
    achievements_playtime: Optional[int]  # playtime at the last achievement fetch, None = never fetched
    achievements_status: AchievementsStatus  # outcome of the last attempt
    achievements_fetched_at: Optional[datetime]  # last successful fetch, None = never fetched


@dataclass(slots=True, frozen=True)
class GameLink:
    """Input of one link_game task."""

    app_id: int
    playtime_minutes: int


@dataclass(slots=True, frozen=True)
class AccountSyncPlan:
    """Result of sync_profile: the work the follow-up tasks have to do.

    games_to_import and games_to_update go to the game import (in parallel), then every entry of
    games_to_link becomes one link_game task.
    """

    account_id: int
    games_hidden: bool  # the platform does not show the games; then all lists are empty
    games_to_import: tuple[int, ...]  # owned, not in the database yet (and not skipped recently)
    games_to_update: tuple[int, ...]  # owned, game data older than the allowed age (and not skipped recently)
    games_to_link: tuple[GameLink, ...]  # owned, new for the account or with changed playtime
