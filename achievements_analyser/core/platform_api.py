"""What the services need from a gaming platform, and the errors it raises. The Steam clients implement it.

Imports neither requests nor the clients, so the services do not load them.
"""

from collections.abc import Collection
from typing import Optional, Protocol

from achievements_analyser.core.account_dto import AccountProfile, AchievementUnlock, OwnedGameEntry, ProfilePage
from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.game_dto import GameSchema, StoreItem
from achievements_analyser.core.game_enums import Language


class PlatformApiError(Exception):
    """A request to the platform failed. The message never contains a secret.

    status_code is the HTTP status if the platform answered with an error status, else None (no connection,
    timeout, unexpected format, ...).
    """

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class UnsupportedAppTypeError(PlatformApiError):
    """The app is of a kind this project does not store (e.g. a soundtrack or a DLC), see AppType."""

    def __init__(self, app_id: int, type_name: str) -> None:
        super().__init__(f"App {app_id} is of type {type_name}, which is not stored")
        self.type_name = type_name  # the platform's name of the type, e.g. "advertising"


class StoreItemUnavailableError(PlatformApiError):
    """The store has no visible entry for this app, although it may have achievements."""

    def __init__(self, app_id: int, name: Optional[str]) -> None:
        super().__init__(f"The store has no visible entry for app {app_id}")
        self.name = name  # some hidden items still have their name (e.g. F1 2019, delisted), most have ""


class AccountNotFoundError(PlatformApiError):
    """The platform knows no account for this id or profile URL."""


class GamesHiddenError(PlatformApiError):
    """The account hides its game details (private profile or private game list)."""


class AchievementsHiddenError(PlatformApiError):
    """The platform does not tell the account's achievements for this game (Steam: HTTP 403, "Profile is not public").

    Steam's key endpoints see a profile like a stranger does: game details that are private or friends only hide the
    achievements, even from the owner of the API key (unlike GetOwnedGames, which shows the owner his games).
    On a public profile single games can be hidden too: games marked private in the library, games the account
    no longer owns, some adult games. A wrong API key gives 403 as well, but fails at fetch_profile already.
    """


class InvalidAccountRefError(ValueError):
    """The text is neither an account id nor a profile URL of the platform."""


class GameDataApi(Protocol):
    """What the game import needs from a platform: achievement schema and store data."""

    def fetch_game_achievements(self, app_id: int, language: Language) -> GameSchema:
        """The texts (set names, achievement names and descriptions) contain only the requested language.

        An app without achievement schema gives a GameSchema without version, sets and achievements. Steam gives the
        same empty answer for an app that does not exist; the store data tells the two apart.
        Raises PlatformApiError for any failure (including a response that does not have the expected format).
        """
        ...

    def fetch_store_item(self, app_id: int, language: Language, dlc_app_ids: Collection[int] = ()) -> StoreItem:
        """Store data of an app. The texts (name, short description) contain only the requested language.

        `dlc_app_ids`: DLCs whose release dates come along. One the store does not show has none and is no failure.
        Raises StoreItemUnavailableError if the store has no visible entry, UnsupportedAppTypeError for a kind of
        app the project does not store, PlatformApiError for any other failure.
        """
        ...


class PlayerAccountApi(Protocol):
    """What the account sync needs from a platform."""

    @property
    def platform(self) -> Platform: ...

    def resolve_account_id(self, ref: str) -> str:
        """The platform's account id for an id or profile URL. Raises InvalidAccountRefError for anything else."""
        ...

    def fetch_profile(self, external_id: str) -> AccountProfile:
        """Steam answers as the API key's owner sees the account, so the privacy comes from fetch_profile_page."""
        ...

    def fetch_profile_page(self, external_id: str) -> ProfilePage:
        """As a stranger sees it. A page that cannot be read counts as not public."""
        ...

    def fetch_owned_games(self, external_id: str) -> tuple[OwnedGameEntry, ...]:
        """Raises GamesHiddenError if the account hides its games."""
        ...

    def game_details_public(self, external_id: str, games: tuple[OwnedGameEntry, ...]) -> Optional[bool]:
        """Whether a stranger sees the achievements, asked for a few of the account's `games`. None if it stays unclear."""
        ...

    def fetch_unlocked_achievements(self, external_id: str, app_id: int) -> tuple[AchievementUnlock, ...]:
        """Raises AchievementsHiddenError if the platform does not show them (e.g. a private profile)."""
        ...
