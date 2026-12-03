"""StatsRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from achievements_analyser.database.group_models import AccountGroup
from achievements_analyser.database.models import OwnedGame, PlayerAccount
from achievements_analyser.database.percentage_bins import BIN_COUNT
from achievements_analyser.database.stats_repository import StatsRepository
from achievements_analyser.database.user_models import WebUser
from achievements_analyser.game_dto import AchievementText
from achievements_analyser.game_enums import AchievementsStatus, AppType, Language, Platform
from achievements_analyser.stats_dto import (
    AchievementCounts,
    AchievementPercent,
    GameFilter,
    GamePercentages,
    GameSummary,
)
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db


def _add_account(session: Session, external_id: str, *owned_app_ids: int, is_public: bool = True) -> int:
    """The account owns the given games, which must be added (and flushed) before. Returns the account id."""
    account = PlayerAccount(platform=Platform.STEAM, external_id=external_id, name="x", display_name="x", is_public=is_public)
    session.add(account)
    session.flush()
    session.add_all(OwnedGame(account_id=account.id, app_id=app_id, playtime_minutes=1) for app_id in owned_app_ids)
    session.flush()
    return account.id


def _add_groups(session: Session, *names: str) -> None:
    user = WebUser(username="alice", password="hash", active=True, fs_uniquifier="alice")
    session.add(user)
    session.flush()
    session.add_all(AccountGroup(name=name, created_by=user.id) for name in names)


def _add_game(session: Session, app_id: int, *percentages: float, app_type: AppType = AppType.GAME, archived: bool = False) -> None:
    achievements = [make_achievement(f"a{index}", global_percent=percent, archived=archived) for index, percent in enumerate(percentages)]
    session.add(make_game(app_id, app_type=app_type, sets=[make_set(achievements=achievements)]))


def test_empty_database(session: Session):
    overview = StatsRepository(session).overview()

    assert (overview.games.total, overview.games.with_achievements, overview.games.without_achievements) == (0, 0, 0)
    assert overview.games.by_app_type == dict.fromkeys(AppType, 0)
    assert (overview.achievements, overview.accounts, overview.groups) == (AchievementCounts(total=0, rare=0), 0, 0)
    assert StatsRepository(session).global_percentage_distribution().counts == (0,) * BIN_COUNT


def test_accounts_and_groups_are_counted_without_any_game(session: Session):
    _add_account(session, "1")
    _add_groups(session, "Friends", "Family")
    session.flush()

    overview = StatsRepository(session).overview()

    assert (overview.accounts, overview.groups) == (1, 2)


def test_overview_counts_games_achievements_accounts_and_groups(session: Session):
    _add_game(session, 620, 50.0, 10.0)  # two achievements
    _add_game(session, 570)  # Dota 2: no achievements
    _add_game(session, 1, 30.0, archived=True)  # only archived achievements: counts as without
    _add_game(session, 431960, 5.0, app_type=AppType.SOFTWARE)
    _add_account(session, "1")
    _add_account(session, "2")
    _add_groups(session, "Friends")
    session.flush()

    overview = StatsRepository(session).overview()

    assert (overview.games.total, overview.games.with_achievements, overview.games.without_achievements) == (4, 2, 2)
    assert overview.games.by_app_type == dict.fromkeys(AppType, 0) | {AppType.GAME: 3, AppType.SOFTWARE: 1}
    assert overview.achievements.total == 3  # the archived one is left out
    assert (overview.accounts, overview.groups) == (2, 1)


def test_overview_counts_rare_achievements_below_ten_percent(session: Session):
    _add_game(session, 620, 0.0, 9.9, 10.0, 80.0)
    _add_game(session, 1, 5.0, archived=True)
    session.flush()

    assert StatsRepository(session).overview().achievements == AchievementCounts(total=4, rare=2)


def test_each_percentage_of_steam_has_its_own_bin_and_100_is_in_the_last_one(session: Session):
    # 0.3, 0.6 and 0.7 are no multiples of 0.1 as floats; dividing and rounding down would put them one bin too low
    _add_game(session, 620, 0.0, 0.3, 0.3, 0.6, 0.7, 9.9, 10.0, 57.9, 99.8, 99.9, 100.0)
    _add_game(session, 1, 50.0, archived=True)
    session.flush()

    histogram = StatsRepository(session).global_percentage_distribution()

    assert histogram.bin_width == 0.1
    assert len(histogram.counts) == 1000
    assert {index: count for index, count in enumerate(histogram.counts) if count} == {
        0: 1, 3: 2, 6: 1, 7: 1, 99: 1, 100: 1, 579: 1, 998: 1, 999: 2
    }


def test_every_tenth_of_a_percent_lands_in_its_bin(session: Session):
    _add_game(session, 620, *(tenths / 10 for tenths in range(1001)))
    session.flush()

    counts = StatsRepository(session).global_percentage_distribution().counts

    assert counts == (1,) * 999 + (2,)


def _filtered_world(session: Session) -> tuple[int, int, int]:
    """Three games; account 1 owns 620 and 570, account 2 owns 570 and 431960, account 3 owns nothing."""
    _add_game(session, 620, 50.0, 10.0)
    _add_game(session, 570, 30.5)
    _add_game(session, 431960, 5.0, app_type=AppType.SOFTWARE)
    session.flush()
    return _add_account(session, "1", 620, 570), _add_account(session, "2", 570, 431960), _add_account(session, "3")


def test_overview_counts_only_games_the_accounts_own_but_every_account(session: Session):
    first, second, _ = _filtered_world(session)
    repository = StatsRepository(session)

    one = repository.overview(GameFilter(frozenset({first})))
    assert (one.games.total, one.games.by_app_type[AppType.GAME], one.achievements.total, one.accounts) == (2, 2, 3, 3)

    # Several accounts: the union of their games, a game owned by both counts once
    both = repository.overview(GameFilter(frozenset({first, second})))
    assert (both.games.total, both.games.by_app_type[AppType.SOFTWARE], both.achievements) == (3, 1, AchievementCounts(total=4, rare=1))


def test_overview_of_an_account_without_games(session: Session):
    *_, empty = _filtered_world(session)

    overview = StatsRepository(session).overview(GameFilter(frozenset({empty})))

    assert (overview.games.total, overview.achievements, overview.accounts) == (0, AchievementCounts(total=0, rare=0), 3)


def test_distribution_counts_only_achievements_of_owned_games(session: Session):
    _, second, _ = _filtered_world(session)

    histogram = StatsRepository(session).global_percentage_distribution(GameFilter(frozenset({second})))

    assert sum(histogram.counts) == 2  # 570: 30.5 %, 431960: 5.0 %


def test_known_accounts(session: Session):
    first, second, _ = _filtered_world(session)

    assert StatsRepository(session).known_accounts({first, second, 999999}) == {first, second}


def _percentages(game: GameSummary) -> GamePercentages:
    assert game.percentages is not None
    return game.percentages


def test_summaries_have_mean_rarest_and_most_common_per_game(session: Session):
    _add_game(session, 620, 10.0, 50.0, 90.0)
    session.flush()

    [portal] = StatsRepository(session).game_summaries(Language.ENGLISH)

    percentages = _percentages(portal)
    assert (portal.app_id, portal.achievements, percentages.average) == (620, 3, 50.0)
    assert (percentages.rarest.api_name, percentages.rarest.global_percent) == ("a0", 10.0)
    assert (percentages.most_common.api_name, percentages.most_common.global_percent) == ("a2", 90.0)


def test_summaries_include_games_without_achievements(session: Session):
    _add_game(session, 570)
    _add_game(session, 1, 30.0, archived=True)  # only archived achievements: counts as without
    session.flush()

    games = StatsRepository(session).game_summaries(Language.ENGLISH)

    assert [(game.app_id, game.achievements, game.percentages) for game in games] == [(1, 0, None), (570, 0, None)]


def test_summaries_leave_out_archived_achievements(session: Session):
    achievements = [make_achievement("old", global_percent=0.1, archived=True), make_achievement("new", global_percent=40.0)]
    session.add(make_game(620, sets=[make_set(achievements=achievements)]))
    session.flush()

    [portal] = StatsRepository(session).game_summaries(Language.ENGLISH)

    percentages = _percentages(portal)
    assert (portal.achievements, percentages.average, percentages.rarest.api_name) == (1, 40.0, "new")


def test_summaries_break_ties_by_api_name(session: Session):
    # Steam rounds to one decimal, so equal percentages are common
    achievements = [make_achievement(name, global_percent=percent) for name, percent in (("b", 5.0), ("a", 5.0), ("d", 70.0), ("c", 70.0))]
    session.add(make_game(620, sets=[make_set(achievements=achievements)]))
    session.flush()

    [portal] = StatsRepository(session).game_summaries(Language.ENGLISH)

    percentages = _percentages(portal)
    assert (percentages.rarest.api_name, percentages.most_common.api_name) == ("a", "c")


def test_summaries_names_fall_back_to_english(session: Session):
    german = {Language.ENGLISH: AchievementText("Wake Up Call", "…"), Language.GERMAN: AchievementText("Weckruf", "…")}
    english = {Language.ENGLISH: AchievementText("Tea Time", "…")}
    achievements = [make_achievement("rare", global_percent=2.0, texts=german), make_achievement("common", global_percent=80.0, texts=english)]
    names = {Language.ENGLISH: "Farming Simulator 22", Language.GERMAN: "Landwirtschafts-Simulator 22"}
    session.add(make_game(1248130, names=names, sets=[make_set(achievements=achievements)]))
    session.add(make_game(620, names={Language.ENGLISH: "Portal 2"}, sets=[make_set(achievements=[make_achievement("x")])]))
    session.flush()

    # Sorted by app_id: 620 before 1248130
    portal, farming = StatsRepository(session).game_summaries(Language.GERMAN)

    assert (farming.name, farming.name_english) == ("Landwirtschafts-Simulator 22", "Farming Simulator 22")
    assert (_percentages(farming).rarest.name, _percentages(farming).most_common.name) == ("Weckruf", "Tea Time")
    assert (portal.name, portal.name_english) == ("Portal 2", "Portal 2")
    # Without any translation the name stays None
    assert _percentages(portal).rarest == AchievementPercent("x", None, 50.0)


def test_summaries_have_header_image_and_type(session: Session):
    session.add(make_game(431960, app_type=AppType.SOFTWARE, header_url="431960.jpg"))
    session.flush()

    [wallpaper] = StatsRepository(session).game_summaries(Language.ENGLISH)

    assert (wallpaper.app_type, wallpaper.header_url) == (AppType.SOFTWARE, "431960.jpg")


def test_summaries_count_public_owners(session: Session):
    _add_game(session, 620, 10.0, 50.0)  # two achievements must not count an owner twice
    _add_game(session, 570)
    _add_game(session, 1)
    session.flush()
    _add_account(session, "1", 620, 570)
    _add_account(session, "2", 620)
    _add_account(session, "3", 620, 1, is_public=False)
    # Public, but hides its achievements: it owns the game all the same
    hiding = _add_account(session, "4", 620)
    session.execute(update(OwnedGame).where(OwnedGame.account_id == hiding).values(achievements_status=AchievementsStatus.HIDDEN))

    games = StatsRepository(session).game_summaries(Language.ENGLISH)

    assert {game.app_id: game.owners for game in games} == {1: 0, 570: 1, 620: 3}


def test_summaries_cover_only_games_the_accounts_own(session: Session):
    first, second, empty = _filtered_world(session)
    repository = StatsRepository(session)

    of_first = repository.game_summaries(Language.ENGLISH, GameFilter(frozenset({first})))
    # Every owner counts, not only the accounts of the filter
    assert [(game.app_id, game.owners) for game in of_first] == [(570, 2), (620, 1)]
    both = GameFilter(frozenset({first, second}))
    assert [game.app_id for game in repository.game_summaries(Language.ENGLISH, both)] == [570, 620, 431960]
    assert repository.game_summaries(Language.ENGLISH, GameFilter(frozenset({empty}))) == []
