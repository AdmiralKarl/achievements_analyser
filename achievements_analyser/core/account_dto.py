"""Data classes for player accounts, passed between the layers (CONVENTIONS.md §4).

Everything a step of the account sync takes or returns is built from simple values (and datetimes),
so a task queue can serialize it.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from achievements_analyser.core.game_enums import AchievementsStatus


@dataclass(slots=True, frozen=True)
class AccountProfile:
    external_id: str  # the platform's account id, for Steam the SteamID64 as text
    display_name: str  # chosen by the player on the platform, can change any time
    # When the player last went offline. While the player is online it is still the previous logoff.
    # None if the platform does not show it (Steam: only for public profiles).
    last_logoff: Optional[datetime]
    avatar_url: Optional[str]  # full URL of the profile picture, None if the platform gives none


@dataclass(slots=True, frozen=True)
class ProfilePage:
    """The account's profile page as a stranger sees it: not logged in and no friend of the account."""

    public: bool
    # The page names recently played games, which proves the game details public. False proves nothing.
    shows_games: bool


@dataclass(slots=True, frozen=True)
class OwnedGameEntry:
    app_id: int
    playtime_minutes: int
    has_stats: bool  # the platform keeps achievement stats for the game (Steam: has_community_visible_stats)


@dataclass(slots=True, frozen=True)
class Privacy:
    """What a stranger sees of the account. Only what everyone may see is stored and shown."""

    profile_public: bool
    game_details_public: Optional[bool]  # games, playtime and achievements; None = could not be found out

    @property
    def shows_games(self) -> bool:
        return self.profile_public and self.game_details_public is True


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
class FetchedAccount:
    """Result of fetch_account: what the platform tells about the account."""

    profile: AccountProfile
    privacy: Privacy
    games: Optional[tuple[OwnedGameEntry, ...]]  # None unless privacy.shows_games


@dataclass(slots=True, frozen=True)
class GameLink:
    """Input of one link_game task."""

    app_id: int
    playtime_minutes: int
    fetch_unlocks: bool  # the stored unlocks are not current (or there are none yet)


@dataclass(slots=True, frozen=True)
class AccountSyncPlan:
    """Result of plan_sync: the work the follow-up tasks have to do."""

    account_id: int
    external_id: str  # for link_game, which asks the platform without reading the account
    games_hidden: bool  # a stranger does not see the games (Privacy.shows_games); then all lists are empty
    games_to_import: tuple[int, ...]  # owned, not in the database yet (and not skipped recently)
    games_to_update: tuple[int, ...]  # owned, game data older than the allowed age (and not skipped recently)
    games_to_link: tuple[GameLink, ...]  # owned, new for the account or with changed playtime
