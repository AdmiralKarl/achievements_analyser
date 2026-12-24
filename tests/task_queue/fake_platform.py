"""The platform for the task tests: game data and accounts in one fake, set up per test."""

from collections.abc import Collection, Mapping
from typing import Final, Optional

from celery.exceptions import SoftTimeLimitExceeded

from achievements_analyser.core.account_dto import AccountProfile, AchievementUnlock, OwnedGameEntry, ProfilePage
from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.game_dto import AchievementText, GameSchema, GameText, StoreItem
from achievements_analyser.core.game_enums import Language
from achievements_analyser.core.platform_api import AccountNotFoundError, GamesHiddenError, StoreItemUnavailableError
from achievements_analyser.crawler.steam_http import SteamApiError
from tests.factories import make_achievement_schema, make_game_schema, make_set_schema, make_store_item

STEAM_ID: Final = "76561198000000001"
OTHER_STEAM_ID: Final = "76561198000000002"


def schema(app_id: int, language: Language, achievements: Collection[str]) -> GameSchema:
    """Version and hash follow the achievements, so a new one is a new schema."""
    return make_game_schema(
        *(make_achievement_schema(name, texts={language: AchievementText(name, "")}) for name in achievements),
        app_id=app_id,
        schema_version=len(achievements) + 1,
        schema_hash=len(achievements) + 1,
        sets=(make_set_schema(names={language: ""}),),
    )


def store_item(app_id: int, language: Language) -> StoreItem:
    return make_store_item(app_id, texts={language: GameText(f"Game {app_id}", None)})


class FakePlatform:
    """GameDataApi and PlayerAccountApi. Apps in `failing` give a SteamApiError, in `broken` a RuntimeError (a bug),
    in `timing_out` the soft time limit, in `skipped` no store entry. Accounts show their games to strangers, except
    `hidden_accounts` (game list hidden) and `private_accounts` (profile page not public)."""

    def __init__(
        self,
        owned: tuple[OwnedGameEntry, ...] = (),
        achievements: Mapping[int, tuple[str, ...]] = {},
        unlocks: Mapping[int, tuple[str, ...]] = {},
        skipped: Collection[int] = (),
        failing: Collection[int] = (),
        broken: Collection[int] = (),
        timing_out: Collection[int] = (),
        unknown_accounts: Collection[str] = (),
        hidden_accounts: Collection[str] = (),
        private_accounts: Collection[str] = (),
    ) -> None:
        self.owned = owned
        self.achievements = achievements
        self.unlocks = unlocks
        self.skipped = skipped
        self.failing = failing
        self.broken = broken
        self.timing_out = timing_out
        self.unknown_accounts = unknown_accounts
        self.hidden_accounts = hidden_accounts
        self.private_accounts = private_accounts
        self.calls: list[int] = []

    @property
    def platform(self) -> Platform:
        return Platform.STEAM

    def resolve_account_id(self, ref: str) -> str:
        if ref in self.unknown_accounts:
            raise AccountNotFoundError(f"No account {ref}")
        return ref

    def fetch_profile(self, external_id: str) -> AccountProfile:
        return AccountProfile(external_id, f"Player {external_id}", last_logoff=None, avatar_url=None)

    def fetch_profile_page(self, external_id: str) -> ProfilePage:
        public = external_id not in self.private_accounts
        return ProfilePage(public=public, shows_games=public)

    def fetch_owned_games(self, external_id: str) -> tuple[OwnedGameEntry, ...]:
        if external_id in self.hidden_accounts:
            raise GamesHiddenError("hidden")
        return self.owned

    def game_details_public(self, external_id: str, games: tuple[OwnedGameEntry, ...]) -> Optional[bool]:
        return True

    def fetch_unlocked_achievements(self, external_id: str, app_id: int) -> tuple[AchievementUnlock, ...]:
        self._call(app_id)
        return tuple(AchievementUnlock(name, None) for name in self.unlocks.get(app_id, ()))

    def fetch_game_achievements(self, app_id: int, language: Language) -> GameSchema:
        self._call(app_id)
        return schema(app_id, language, self.achievements.get(app_id, ()))

    def fetch_store_item(self, app_id: int, language: Language, dlc_app_ids: Collection[int] = ()) -> StoreItem:
        self._call(app_id)
        if app_id in self.skipped:
            raise StoreItemUnavailableError(app_id, None)
        return store_item(app_id, language)

    def _call(self, app_id: int) -> None:
        self.calls.append(app_id)
        if app_id in self.failing:
            raise SteamApiError("Steam answered 503", 503)
        if app_id in self.broken:
            raise RuntimeError("a bug")
        if app_id in self.timing_out:
            raise SoftTimeLimitExceeded()
