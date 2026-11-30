"""AccountSyncService with fakes for the platform and the database (no Docker needed)."""

from collections.abc import Collection, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Optional

import pytest

from achievements_analyser.account_dto import (
    AccountProfile,
    AccountSyncPlan,
    AchievementUnlock,
    GameLink,
    OwnedGameEntry,
    OwnedGameState,
)
from achievements_analyser.account_sync import AccountSyncService, LinkResult
from achievements_analyser.crawler.steam_account_client import AchievementsHiddenError, GamesHiddenError
from achievements_analyser.game_enums import AchievementsStatus, Platform

STEAM_ID = "76561198000000003"
PROFILE = AccountProfile(
    STEAM_ID, "Dave6767", is_public=True, last_logoff=datetime(2026, 11, 22, 2, 40, 7, tzinfo=UTC), avatar_url=None
)
UNLOCK = AchievementUnlock("ACH_A", datetime(2017, 6, 24, tzinfo=UTC))
NOW = datetime.now(UTC)
FRESH, STALE = NOW - timedelta(days=1), NOW - timedelta(days=30)
# Older than DEFAULT_UNLOCKS_MAX_AGE with room to spare, so the test does not depend on how fast it runs
OLD = NOW - timedelta(days=31)


def pending(playtime: int) -> OwnedGameState:
    """Owned game whose unlocks were never fetched."""
    return OwnedGameState(playtime, None, AchievementsStatus.PENDING, None)


def fetched(playtime: int, achievements_playtime: Optional[int] = None, at: datetime = FRESH) -> OwnedGameState:
    """Owned game whose unlocks were fetched, by default for its current playtime."""
    at_playtime = playtime if achievements_playtime is None else achievements_playtime
    return OwnedGameState(playtime, at_playtime, AchievementsStatus.FETCHED, at)


class FakeApi:
    def __init__(self, games: tuple[OwnedGameEntry, ...] = (), games_hidden: bool = False,
                 unlocks: tuple[AchievementUnlock, ...] = (UNLOCK,), achievements_hidden: bool = False) -> None:
        self.games = games
        self.games_hidden = games_hidden
        self.achievements_hidden = achievements_hidden
        self.unlocks = unlocks
        self.unlock_requests: list[tuple[str, int]] = []

    @property
    def platform(self) -> Platform:
        return Platform.STEAM

    def resolve_account_id(self, ref: str) -> str:
        return STEAM_ID

    def fetch_profile(self, external_id: str) -> AccountProfile:
        return PROFILE

    def fetch_owned_games(self, external_id: str) -> tuple[OwnedGameEntry, ...]:
        if self.games_hidden:
            raise GamesHiddenError("hidden")
        return self.games

    def fetch_unlocked_achievements(self, external_id: str, app_id: int) -> tuple[AchievementUnlock, ...]:
        self.unlock_requests.append((external_id, app_id))
        if self.achievements_hidden:
            raise AchievementsHiddenError("Profile is not public", 403)
        return self.unlocks


class FakeStore:
    ACCOUNT_ID = 7

    def __init__(self, known_account: bool = True, owned: Optional[dict[int, OwnedGameState]] = None,
                 game_ages: Optional[dict[int, datetime]] = None, achievements: Optional[dict[int, frozenset[str]]] = None,
                 skip_ages: Optional[dict[int, datetime]] = None) -> None:
        self.known_account = known_account
        self.owned = owned or {}
        self.ages = game_ages or {}
        self.skips = skip_ages or {}
        self.achievements = achievements or {}
        self.saved_accounts: list[tuple[Platform, AccountProfile, Optional[str]]] = []
        self.saved_unlocks: list[tuple[int, tuple[AchievementUnlock, ...], int]] = []

    def find_account(self, platform: Platform, external_id: str) -> Optional[int]:
        return self.ACCOUNT_ID if self.known_account else None

    def save_account(self, platform: Platform, profile: AccountProfile, name: Optional[str]) -> int:
        self.saved_accounts.append((platform, profile, name))
        return self.ACCOUNT_ID

    def get_external_id(self, account_id: int) -> str:
        return STEAM_ID

    def get_owned_games(self, account_id: int) -> Mapping[int, OwnedGameState]:
        return self.owned

    def game_ages(self, app_ids: Collection[int]) -> Mapping[int, datetime]:
        return {app_id: age for app_id, age in self.ages.items() if app_id in app_ids}

    def skip_ages(self, app_ids: Collection[int]) -> Mapping[int, datetime]:
        return {app_id: age for app_id, age in self.skips.items() if app_id in app_ids}

    def achievement_names(self, app_id: int) -> Optional[frozenset[str]]:
        return self.achievements.get(app_id)

    def get_owned_game(self, account_id: int, app_id: int) -> Optional[OwnedGameState]:
        return self.owned.get(app_id)

    def save_owned_game(self, account_id: int, app_id: int, playtime_minutes: int) -> None:
        before = self.owned.get(app_id)
        self.owned[app_id] = pending(playtime_minutes) if before is None else replace(before, playtime_minutes=playtime_minutes)

    def save_unlocks(self, account_id: int, app_id: int, unlocks: Collection[AchievementUnlock], playtime_minutes: int) -> None:
        self.saved_unlocks.append((app_id, tuple(unlocks), playtime_minutes))
        self.owned[app_id] = fetched(self.owned[app_id].playtime_minutes, playtime_minutes, at=NOW)

    def save_achievements_status(self, account_id: int, app_id: int, status: AchievementsStatus) -> None:
        self.owned[app_id] = replace(self.owned[app_id], achievements_status=status)



def test_plan_sorts_owned_games_into_import_update_and_link():
    games = (
        OwnedGameEntry(10, 0),  # not in the database, never played
        OwnedGameEntry(20, 60),  # stale game data, playtime changed
        OwnedGameEntry(30, 90),  # fresh, unchanged and unlocks current
        OwnedGameEntry(40, 5),  # fresh, linked earlier but unlocks not current (e.g. schema was outdated)
        OwnedGameEntry(50, 0),  # fresh, unchanged, never fetched (playtime 0 can also be a private playtime)
        OwnedGameEntry(60, 90),  # fresh, unchanged, but unlocks fetched long ago
        OwnedGameEntry(70, 90),  # fresh, unchanged, but the achievements were hidden last time
    )
    owned = {
        20: fetched(30),
        30: fetched(90),
        40: pending(5),
        50: pending(0),
        60: fetched(90, at=OLD),
        70: replace(fetched(90), achievements_status=AchievementsStatus.HIDDEN),
    }
    store = FakeStore(owned=owned, game_ages={20: STALE, 30: FRESH, 40: FRESH, 50: FRESH, 60: FRESH, 70: FRESH})

    plan = AccountSyncService(FakeApi(games), store).sync_profile("ref")

    assert plan == AccountSyncPlan(
        account_id=FakeStore.ACCOUNT_ID,
        games_hidden=False,
        games_to_import=(10,),
        games_to_update=(20,),
        games_to_link=(
            GameLink(10, 0), GameLink(20, 60), GameLink(40, 5), GameLink(50, 0), GameLink(60, 90), GameLink(70, 90),
        ),
    )
    assert store.saved_accounts == [(Platform.STEAM, PROFILE, None)]


def test_plan_leaves_out_recently_skipped_apps_but_still_links_them():
    games = (
        OwnedGameEntry(10, 30),  # skipped yesterday, not in the database
        OwnedGameEntry(20, 30),  # skipped long ago: checked again
        OwnedGameEntry(30, 30),  # stored, stale, but skipped yesterday (e.g. removed from the store)
    )
    store = FakeStore(game_ages={30: STALE}, skip_ages={10: FRESH, 20: NOW - timedelta(days=31), 30: FRESH})

    plan = AccountSyncService(FakeApi(games), store).sync_profile("ref")

    assert (plan.games_to_import, plan.games_to_update) == ((20,), ())
    assert [link.app_id for link in plan.games_to_link] == [10, 20, 30]


def test_new_account_needs_a_name():
    with pytest.raises(ValueError, match="needs a name"):
        AccountSyncService(FakeApi(), FakeStore(known_account=False)).sync_profile("ref")


def test_new_account_with_name_is_saved():
    store = FakeStore(known_account=False)

    AccountSyncService(FakeApi(), store).sync_profile("ref", "Dave")

    assert store.saved_accounts == [(Platform.STEAM, PROFILE, "Dave")]


def test_hidden_games_mark_the_account_as_not_public():
    store = FakeStore()

    plan = AccountSyncService(FakeApi(games_hidden=True), store).sync_profile("ref")

    assert plan == AccountSyncPlan(FakeStore.ACCOUNT_ID, True, (), (), ())
    [(_, profile, _)] = store.saved_accounts
    assert profile.is_public is False


def test_link_missing_game():
    store = FakeStore()

    assert AccountSyncService(FakeApi(), store).link_game(7, 620, 100) is LinkResult.GAME_MISSING
    assert store.owned == {}


def test_link_fetches_unlocks_for_a_new_played_game():
    api, store = FakeApi(), FakeStore(achievements={620: frozenset({"ACH_A", "ACH_B"})})

    assert AccountSyncService(api, store).link_game(7, 620, 100) is LinkResult.UNLOCKS_UPDATED
    assert api.unlock_requests == [(STEAM_ID, 620)]
    assert store.saved_unlocks == [(620, (UNLOCK,), 100)]


def test_link_without_fetching_when_unlocks_are_current():
    api, store = FakeApi(), FakeStore(owned={620: fetched(100)}, achievements={620: frozenset({"ACH_A"})})

    assert AccountSyncService(api, store).link_game(7, 620, 100) is LinkResult.LINKED
    assert api.unlock_requests == []


@pytest.mark.parametrize(
    ("owned", "playtime"),
    [
        ({}, 0),  # playtime 0: never played, or a private playtime
        ({620: fetched(100, at=OLD)}, 100),  # same playtime, but fetched long ago
        ({620: replace(fetched(100), achievements_status=AchievementsStatus.HIDDEN)}, 100),  # hidden last time
    ],
)
def test_link_fetches_regardless_of_the_playtime(owned: dict[int, OwnedGameState], playtime: int):
    api, store = FakeApi(), FakeStore(owned=owned, achievements={620: frozenset({"ACH_A"})})

    assert AccountSyncService(api, store).link_game(7, 620, playtime) is LinkResult.UNLOCKS_UPDATED
    assert api.unlock_requests == [(STEAM_ID, 620)]
    assert store.owned[620].achievements_status is AchievementsStatus.FETCHED


def test_link_game_without_achievements_marks_unlocks_current_without_a_request():
    api, store = FakeApi(), FakeStore(achievements={570: frozenset()})

    assert AccountSyncService(api, store).link_game(7, 570, 500) is LinkResult.LINKED
    assert api.unlock_requests == []
    assert store.saved_unlocks == [(570, (), 500)]


def test_link_with_unknown_achievement_reports_outdated_schema_and_stores_no_unlocks():
    api = FakeApi(unlocks=(UNLOCK, AchievementUnlock("ACH_NEW", None)))
    store = FakeStore(achievements={620: frozenset({"ACH_A"})})

    assert AccountSyncService(api, store).link_game(7, 620, 100) is LinkResult.SCHEMA_OUTDATED
    assert store.saved_unlocks == []
    # Owned game is stored, but its unlocks are not current, so the next plan links it again
    assert store.owned[620] == replace(pending(100), achievements_status=AchievementsStatus.SCHEMA_OUTDATED)


def test_link_with_hidden_achievements_stores_the_owned_game_but_no_unlocks():
    api = FakeApi(achievements_hidden=True)
    store = FakeStore(achievements={220: frozenset({"ACH_A"})})

    assert AccountSyncService(api, store).link_game(7, 220, 100) is LinkResult.ACHIEVEMENTS_HIDDEN
    assert api.unlock_requests == [(STEAM_ID, 220)]
    assert store.saved_unlocks == []
    # Playtime stored, unlocks not current: the next sync asks again (the profile may be public by then)
    assert store.owned[220] == replace(pending(100), achievements_status=AchievementsStatus.HIDDEN)


def test_hidden_achievements_keep_the_unlocks_of_an_earlier_fetch():
    """The profile was public once and is private now: the old unlocks stay as a lower bound."""
    api = FakeApi(achievements_hidden=True)
    store = FakeStore(owned={220: fetched(50, at=STALE)}, achievements={220: frozenset({"ACH_A"})})

    assert AccountSyncService(api, store).link_game(7, 220, 100) is LinkResult.ACHIEVEMENTS_HIDDEN
    assert store.owned[220] == OwnedGameState(100, 50, AchievementsStatus.HIDDEN, STALE)
