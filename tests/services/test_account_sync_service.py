"""AccountSyncService with fakes for the platform and the database (no Docker needed)."""

from collections.abc import Collection, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Optional

import pytest

from achievements_analyser.core.account_dto import (
    AccountProfile,
    AchievementUnlock,
    OwnedGameEntry,
    OwnedGameState,
    Privacy,
    ProfilePage,
)
from achievements_analyser.core.account_enums import AchievementsStatus, Platform
from achievements_analyser.core.platform_api import AchievementsHiddenError, GamesHiddenError
from achievements_analyser.core.stores import AccountNameMissingError
from achievements_analyser.services.account_sync_service import (
    AccountSyncPlan,
    AccountSyncService,
    FetchedAccount,
    GameLink,
    LinkResult,
)
from tests.fakes import FakeTransactions

STEAM_ID = "76561198000000003"
ACCOUNT_ID = 7
PROFILE = AccountProfile(STEAM_ID, "Dave6767", last_logoff=datetime(2026, 11, 22, 2, 40, 7, tzinfo=UTC), avatar_url=None)
PUBLIC = Privacy(profile_public=True, game_details_public=True)
PAGE_WITH_GAMES = ProfilePage(public=True, shows_games=True)
UNLOCK = AchievementUnlock("ACH_A", datetime(2017, 6, 24, tzinfo=UTC))
NOW = datetime.now(UTC)
FRESH, STALE = NOW - timedelta(days=1), NOW - timedelta(days=30)
GAME_MAX_AGE, SKIP_MAX_AGE, UNLOCKS_MAX_AGE = timedelta(days=7), timedelta(days=30), timedelta(days=30)
# Older than UNLOCKS_MAX_AGE with room to spare, so the test does not depend on how fast it runs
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
                 unlocks: tuple[AchievementUnlock, ...] = (UNLOCK,), achievements_hidden: bool = False,
                 page: ProfilePage = PAGE_WITH_GAMES, probe: Optional[bool] = True) -> None:
        self.transactions: Optional[FakeTransactions[FakeStore]] = None  # set by _service
        self.games = games
        self.games_hidden = games_hidden
        self.page = page
        self.probe = probe
        self.asked: list[str] = []  # the calls about the account's privacy
        self.achievements_hidden = achievements_hidden
        self.unlocks = unlocks
        self.unlock_requests: list[tuple[str, int]] = []

    @property
    def platform(self) -> Platform:
        return Platform.STEAM

    def resolve_account_id(self, ref: str) -> str:
        self._assert_no_transaction()
        return STEAM_ID

    def fetch_profile(self, external_id: str) -> AccountProfile:
        self._assert_no_transaction()
        return PROFILE

    def fetch_profile_page(self, external_id: str) -> ProfilePage:
        self._assert_no_transaction()
        self.asked.append("page")
        return self.page

    def fetch_owned_games(self, external_id: str) -> tuple[OwnedGameEntry, ...]:
        self._assert_no_transaction()
        self.asked.append("games")
        if self.games_hidden:
            raise GamesHiddenError("hidden")
        return self.games

    def game_details_public(self, external_id: str, games: tuple[OwnedGameEntry, ...]) -> Optional[bool]:
        self._assert_no_transaction()
        assert games == self.games
        self.asked.append("probe")
        return self.probe

    def fetch_unlocked_achievements(self, external_id: str, app_id: int) -> tuple[AchievementUnlock, ...]:
        self._assert_no_transaction()
        self.unlock_requests.append((external_id, app_id))
        if self.achievements_hidden:
            raise AchievementsHiddenError("Profile is not public", 403)
        return self.unlocks

    def _assert_no_transaction(self) -> None:
        if self.transactions is not None:
            self.transactions.assert_closed("the platform")


class FakeStore:
    def __init__(self, known_account: bool = True, owned: Optional[dict[int, OwnedGameState]] = None,
                 game_ages: Optional[dict[int, datetime]] = None, achievements: Optional[dict[int, frozenset[str]]] = None,
                 skip_ages: Optional[dict[int, datetime]] = None,
                 later_achievements: Optional[dict[int, frozenset[str]]] = None) -> None:
        self.known_account = known_account
        self.owned = owned or {}
        self.ages = game_ages or {}
        self.skips = skip_ages or {}
        self.achievements = achievements or {}
        # From the second read on, as if the game had been imported in between
        self.later_achievements = later_achievements
        self.achievement_reads = 0
        self.saved_accounts: list[tuple[Platform, AccountProfile, Privacy, Optional[str]]] = []
        self.saved_unlocks: list[tuple[int, tuple[AchievementUnlock, ...], int]] = []

    def save_account(self, platform: Platform, profile: AccountProfile, privacy: Privacy, name: Optional[str]) -> int:
        if name is None and not self.known_account:
            raise AccountNameMissingError("A new account needs a name")
        self.saved_accounts.append((platform, profile, privacy, name))
        return ACCOUNT_ID

    def get_owned_games(self, account_id: int) -> Mapping[int, OwnedGameState]:
        return self.owned

    def game_ages(self, app_ids: Collection[int]) -> Mapping[int, datetime]:
        return {app_id: age for app_id, age in self.ages.items() if app_id in app_ids}

    def skip_ages(self, app_ids: Collection[int]) -> Mapping[int, datetime]:
        return {app_id: age for app_id, age in self.skips.items() if app_id in app_ids}

    def achievement_names(self, app_id: int) -> Optional[frozenset[str]]:
        self.achievement_reads += 1
        if self.achievement_reads > 1 and self.later_achievements is not None:
            return self.later_achievements.get(app_id)
        return self.achievements.get(app_id)

    def save_owned_game(self, account_id: int, app_id: int, playtime_minutes: int) -> None:
        before = self.owned.get(app_id)
        self.owned[app_id] = pending(playtime_minutes) if before is None else replace(before, playtime_minutes=playtime_minutes)

    def save_unlocks(self, account_id: int, app_id: int, unlocks: Collection[AchievementUnlock], playtime_minutes: int) -> None:
        self.saved_unlocks.append((app_id, tuple(unlocks), playtime_minutes))
        self.owned[app_id] = fetched(self.owned[app_id].playtime_minutes, playtime_minutes, at=NOW)

    def save_achievements_status(self, account_id: int, app_id: int, status: AchievementsStatus) -> None:
        self.owned[app_id] = replace(self.owned[app_id], achievements_status=status)


def _service(api: FakeApi, store: FakeStore) -> AccountSyncService:
    transactions = FakeTransactions(store)
    api.transactions = transactions
    return AccountSyncService(api, transactions, GAME_MAX_AGE, SKIP_MAX_AGE, UNLOCKS_MAX_AGE)


def _plan(api: FakeApi, store: FakeStore, name: Optional[str] = None) -> AccountSyncPlan:
    service = _service(api, store)
    return service.plan_sync(service.fetch_account("ref"), name)


def _link(api: FakeApi, store: FakeStore, app_id: int, playtime: int, fetch_unlocks: bool = True) -> LinkResult:
    return _service(api, store).link_game(ACCOUNT_ID, STEAM_ID, GameLink(app_id, playtime, fetch_unlocks))


def test_fetch_account_asks_only_the_platform():
    store = FakeStore()
    api = FakeApi((OwnedGameEntry(620, 100, True),))

    assert _service(api, store).fetch_account("ref") == FetchedAccount(PROFILE, PUBLIC, (OwnedGameEntry(620, 100, True),))
    assert store.saved_accounts == []
    assert api.asked == ["page", "games"]  # the page shows recently played games: no probe


def test_a_closed_profile_page_hides_everything_without_asking_for_the_games():
    api = FakeApi((OwnedGameEntry(620, 100, True),), page=ProfilePage(public=False, shows_games=False))

    fetched = _service(api, FakeStore()).fetch_account("ref")

    assert fetched == FetchedAccount(replace(PROFILE, last_logoff=None), Privacy(False, False), None)
    assert api.asked == ["page"]


def test_hidden_games_need_no_probe():
    api = FakeApi(games_hidden=True)

    assert _service(api, FakeStore()).fetch_account("ref") == FetchedAccount(PROFILE, Privacy(True, False), None)
    assert api.asked == ["page", "games"]


@pytest.mark.parametrize("probe", [True, False, None])
def test_without_recently_played_games_the_probe_decides(probe: Optional[bool]):
    games = (OwnedGameEntry(620, 100, True),)
    api = FakeApi(games, page=ProfilePage(public=True, shows_games=False), probe=probe)

    fetched = _service(api, FakeStore()).fetch_account("ref")

    assert fetched == FetchedAccount(PROFILE, Privacy(True, probe), games if probe else None)
    assert api.asked == ["page", "games", "probe"]


def test_plan_sorts_owned_games_into_import_update_and_link():
    games = (
        OwnedGameEntry(10, 0, False),  # not in the database, never played
        OwnedGameEntry(20, 60, False),  # stale game data, playtime changed
        OwnedGameEntry(30, 90, False),  # fresh, unchanged and unlocks current
        OwnedGameEntry(40, 5, False),  # fresh, linked earlier but unlocks not current (e.g. schema was outdated)
        OwnedGameEntry(50, 0, False),  # fresh, unchanged, never fetched (playtime 0 can also be a private playtime)
        OwnedGameEntry(60, 90, False),  # fresh, unchanged, but unlocks fetched long ago
        OwnedGameEntry(70, 90, False),  # fresh, unchanged, but the achievements were hidden last time
        OwnedGameEntry(80, 90, False),  # stored playtime differs, but the unlocks are current for 90
    )
    owned = {
        20: fetched(30),
        30: fetched(90),
        40: pending(5),
        50: pending(0),
        60: fetched(90, at=OLD),
        70: replace(fetched(90), achievements_status=AchievementsStatus.HIDDEN),
        80: fetched(85, achievements_playtime=90),
    }
    ages = {20: STALE, 30: FRESH, 40: FRESH, 50: FRESH, 60: FRESH, 70: FRESH, 80: FRESH}
    store = FakeStore(owned=owned, game_ages=ages)

    plan = _plan(FakeApi(games), store)

    assert plan == AccountSyncPlan(
        account_id=ACCOUNT_ID,
        external_id=STEAM_ID,
        games_hidden=False,
        games_to_import=(10,),
        games_to_update=(20,),
        games_to_link=(
            GameLink(10, 0, True), GameLink(20, 60, True), GameLink(40, 5, True), GameLink(50, 0, True),
            GameLink(60, 90, True), GameLink(70, 90, True), GameLink(80, 90, False),
        ),
    )
    assert store.saved_accounts == [(Platform.STEAM, PROFILE, PUBLIC, None)]


def test_plan_reads_in_one_transaction():
    api, store = FakeApi((OwnedGameEntry(620, 100, False),)), FakeStore()

    _plan(api, store)

    assert api.transactions is not None
    assert api.transactions.commits == 1


def test_plan_leaves_out_recently_skipped_apps_but_still_links_them():
    games = (
        OwnedGameEntry(10, 30, False),  # skipped yesterday, not in the database
        OwnedGameEntry(20, 30, False),  # skipped long ago: checked again
        OwnedGameEntry(30, 30, False),  # stored, stale, but skipped yesterday (e.g. removed from the store)
    )
    store = FakeStore(game_ages={30: STALE}, skip_ages={10: FRESH, 20: NOW - timedelta(days=31), 30: FRESH})

    plan = _plan(FakeApi(games), store)

    assert (plan.games_to_import, plan.games_to_update) == ((20,), ())
    assert [link.app_id for link in plan.games_to_link] == [10, 20, 30]


def test_new_account_needs_a_name():
    with pytest.raises(AccountNameMissingError, match="needs a name"):
        _plan(FakeApi(), FakeStore(known_account=False))


def test_new_account_with_name_is_saved():
    store = FakeStore(known_account=False)

    _plan(FakeApi(), store, "Dave")

    assert store.saved_accounts == [(Platform.STEAM, PROFILE, PUBLIC, "Dave")]


@pytest.mark.parametrize(
    "api",
    [
        FakeApi(games_hidden=True),
        FakeApi((OwnedGameEntry(620, 100, True),), page=ProfilePage(public=False, shows_games=False)),
        FakeApi((OwnedGameEntry(620, 100, True),), page=ProfilePage(public=True, shows_games=False), probe=None),
    ],
    ids=["hidden", "profile_private", "unknown"],
)
def test_games_a_stranger_does_not_see_are_not_planned(api: FakeApi):
    store = FakeStore()

    plan = _plan(api, store)

    assert plan == AccountSyncPlan(ACCOUNT_ID, STEAM_ID, True, (), (), ())
    [(_, _, privacy, _)] = store.saved_accounts
    assert not privacy.shows_games


def test_link_missing_game():
    api, store = FakeApi(), FakeStore()

    assert _link(api, store, 620, 100) is LinkResult.GAME_MISSING
    assert (store.owned, api.unlock_requests) == ({}, [])


def test_link_fetches_unlocks_between_two_transactions():
    api, store = FakeApi(), FakeStore(achievements={620: frozenset({"ACH_A", "ACH_B"})})

    assert _link(api, store, 620, 100) is LinkResult.UNLOCKS_UPDATED
    assert api.unlock_requests == [(STEAM_ID, 620)]
    assert store.saved_unlocks == [(620, (UNLOCK,), 100)]
    assert api.transactions is not None
    assert api.transactions.commits == 2


def test_link_without_fetching_when_the_plan_says_so():
    api, store = FakeApi(), FakeStore(owned={620: fetched(90, 100)}, achievements={620: frozenset({"ACH_A"})})

    assert _link(api, store, 620, 100, fetch_unlocks=False) is LinkResult.LINKED
    assert api.unlock_requests == []
    assert store.saved_unlocks == []
    assert store.owned[620].playtime_minutes == 100


def test_link_game_without_achievements_marks_unlocks_current_without_a_request():
    api, store = FakeApi(), FakeStore(achievements={570: frozenset()})

    assert _link(api, store, 570, 500) is LinkResult.LINKED
    assert api.unlock_requests == []
    assert store.saved_unlocks == [(570, (), 500)]


def test_link_game_that_got_achievements_meanwhile_leaves_the_unlocks_for_the_next_sync():
    api = FakeApi()
    store = FakeStore(achievements={620: frozenset()}, later_achievements={620: frozenset({"ACH_A"})})

    assert _link(api, store, 620, 100) is LinkResult.LINKED
    assert (api.unlock_requests, store.saved_unlocks) == ([], [])
    assert store.owned[620] == pending(100)


def test_link_with_unknown_achievement_reports_outdated_schema_and_stores_no_unlocks():
    api = FakeApi(unlocks=(UNLOCK, AchievementUnlock("ACH_NEW", None)))
    store = FakeStore(achievements={620: frozenset({"ACH_A"})})

    assert _link(api, store, 620, 100) is LinkResult.SCHEMA_OUTDATED
    assert store.saved_unlocks == []
    # Owned game is stored, but its unlocks are not current, so the next plan links it again
    assert store.owned[620] == replace(pending(100), achievements_status=AchievementsStatus.SCHEMA_OUTDATED)


def test_link_with_hidden_achievements_stores_the_owned_game_but_no_unlocks():
    api = FakeApi(achievements_hidden=True)
    store = FakeStore(achievements={220: frozenset({"ACH_A"})})

    assert _link(api, store, 220, 100) is LinkResult.ACHIEVEMENTS_HIDDEN
    assert api.unlock_requests == [(STEAM_ID, 220)]
    assert store.saved_unlocks == []
    # Playtime stored, unlocks not current: the next sync asks again (the profile may be public by then)
    assert store.owned[220] == replace(pending(100), achievements_status=AchievementsStatus.HIDDEN)


def test_hidden_achievements_keep_the_unlocks_of_an_earlier_fetch():
    """The profile was public once and is private now: the old unlocks stay as a lower bound."""
    api = FakeApi(achievements_hidden=True)
    store = FakeStore(owned={220: fetched(50, at=STALE)}, achievements={220: frozenset({"ACH_A"})})

    assert _link(api, store, 220, 100) is LinkResult.ACHIEVEMENTS_HIDDEN
    assert store.owned[220] == OwnedGameState(100, 50, AchievementsStatus.HIDDEN, STALE)


def test_link_can_be_repeated():
    api, store = FakeApi(), FakeStore(achievements={620: frozenset({"ACH_A"})})

    assert _link(api, store, 620, 100) is LinkResult.UNLOCKS_UPDATED
    assert _link(api, store, 620, 100) is LinkResult.UNLOCKS_UPDATED
    assert store.owned[620] == fetched(100, at=NOW)
