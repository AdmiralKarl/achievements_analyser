"""CompletionHistoryRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Final, Optional

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.available_since_dto import AvailableSinceSources
from achievements_analyser.core.game_enums import Language
from achievements_analyser.core.unlock_dates_dto import AchievementDates, Unlock
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.available_since_models import AchievementAvailableSince, AchievementUpdate
from achievements_analyser.database.models.game_models import Achievement, AchievementPercentHistory
from achievements_analyser.database.repositories.account_stats_repository import AccountStatsRepository
from achievements_analyser.database.repositories.completion_history_repository import CompletionHistoryRepository
from achievements_analyser.database.repositories.group_stats_repository import GroupStatsRepository
from achievements_analyser.services.completion_history_service import CompletionHistoryService
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

CIV, FEZ, ABZU, RAFT, EMPTY = 10, 20, 30, 40, 50
RELEASED: Final = datetime(2016, 10, 21, tzinfo=UTC)
IMPORTED: Final = datetime(2026, 12, 1, 12, tzinfo=UTC)
# 23:30 in UTC is the next day in Berlin
UNLOCKED: Final = datetime(2018, 3, 4, 23, 30, tzinfo=UTC)
FETCHED: Final = datetime(2026, 12, 20, 8, tzinfo=UTC)
TODAY: Final = date(2026, 12, 23)


def _achievement(api_name: str, archived: bool = False) -> Achievement:
    achievement = make_achievement(api_name, archived=archived)
    achievement.first_seen_at = IMPORTED
    return achievement


@pytest.fixture(autouse=True)
def games(session: Session) -> None:
    """Civ with three achievements, an archived one and a DLC; the other games with "a" and "b", one without any."""
    base = make_set(achievements=[_achievement("a"), _achievement("b"), _achievement("c"), _achievement("gone", archived=True)])
    dlc = make_set(1, dlc_app_id=11, display_order=1, names={Language.ENGLISH: "Rise and Fall"}, achievements=[_achievement("dlc")])
    dlc.dlc_release_date = datetime(2018, 2, 8, 5, tzinfo=UTC)
    session.add_all([
        make_game(CIV, release_date=RELEASED, names={Language.ENGLISH: "Civ", Language.GERMAN: "Zivilisation"}, sets=[base, dlc]),
        *(make_game(app_id, sets=[make_set(achievements=[_achievement("a"), _achievement("b")])]) for app_id in (FEZ, ABZU, RAFT)),
        make_game(EMPTY),
    ])
    session.flush()


def _add_account(session: Session, name: str, owned: Mapping[int, Optional[Mapping[str, Optional[datetime]]]]) -> int:
    """`owned`: the unlocks by app id, None if they were never fetched."""
    account = PlayerAccount(
        platform=Platform.STEAM, external_id=name, name=name, display_name=name, is_public=True, game_details_public=True,
        owned_games=[
            OwnedGame(
                app_id=app_id,
                playtime_minutes=1,
                achievements_fetched_at=None if unlocks is None else FETCHED,
                unlocked_achievements=[UnlockedAchievement(api_name=api_name, unlocked_at=at) for api_name, at in (unlocks or {}).items()],
            )
            for app_id, unlocks in owned.items()
        ],
    )
    session.add(account)
    session.flush()
    return account.id


def test_dates_of_a_game(session: Session) -> None:
    repository = CompletionHistoryRepository(session)
    ada = _add_account(session, "Ada", {CIV: {"a": UNLOCKED, "b": None, "gone": UNLOCKED}, FEZ: {}, EMPTY: {}})
    # Not asked for, but proves that the achievement existed
    _add_account(session, "Ben", {CIV: {"c": datetime(2017, 1, 1, tzinfo=UTC)}, ABZU: {"a": UNLOCKED}})
    update = AchievementUpdate(app_id=CIV, available_since=date(2017, 5, 1), name="Patch 2")
    session.add(update)
    session.flush()
    session.add(AchievementAvailableSince(app_id=CIV, api_name="b", update_id=update.id))
    session.add_all(
        AchievementPercentHistory(app_id=CIV, api_name="a", first_seen_at=seen, last_seen_at=seen, set_id=0, percent_tenths=tenths)
        for seen, tenths in ((datetime(2026, 11, 20, tzinfo=UTC), 100), (datetime(2026, 12, 5, tzinfo=UTC), 110))
    )
    session.flush()

    [game] = repository.games([ada], Language.GERMAN, min_owners=1)

    release, imported = RELEASED.date(), IMPORTED.date()
    assert (game.app_id, game.name) == (CIV, "Zivilisation")
    assert sorted(game.achievements, key=lambda achievement: achievement.api_name) == [
        AchievementDates("a", AvailableSinceSources(None, None, None, release, date(2018, 3, 4)), date(2026, 11, 20), None),
        AchievementDates("b", AvailableSinceSources(date(2017, 5, 1), None, None, release, None), imported, "Patch 2"),
        AchievementDates("c", AvailableSinceSources(None, None, None, release, date(2017, 1, 1)), imported, None),
        AchievementDates("dlc", AvailableSinceSources(None, date(2018, 2, 8), None, release, None), imported, "Rise and Fall"),
    ]
    assert game.unlocks == {ada: {"a": Unlock(date(2018, 3, 4), None), "b": Unlock(None, FETCHED.date())}}


def test_only_games_enough_accounts_own(session: Session) -> None:
    repository = CompletionHistoryRepository(session)
    unlocks = {"a": UNLOCKED}
    ada = _add_account(session, "Ada", {CIV: unlocks, FEZ: unlocks, ABZU: None, RAFT: None, EMPTY: {}})
    ben = _add_account(session, "Ben", {CIV: unlocks, FEZ: None, ABZU: None, EMPTY: {}})
    _add_account(session, "Cleo", {RAFT: unlocks})

    def app_ids(min_owners: int) -> list[int]:
        return [game.app_id for game in repository.games([ada, ben], Language.ENGLISH, min_owners)]

    assert app_ids(1) == app_ids(2) == [CIV, FEZ]
    assert [game.unlocks.keys() for game in repository.games([ada, ben], Language.ENGLISH, 2)] == [{ada, ben}, {ada}]
    # Raft is only Ada's
    assert repository.not_counted_games([ada, ben], 1) == 2
    assert repository.not_counted_games([ada, ben], 2) == 1
    assert GroupStatsRepository(session).figures([[ada, ben]])[0].not_counted_games == 1


def test_accounts_without_games(session: Session) -> None:
    repository = CompletionHistoryRepository(session)
    ada = _add_account(session, "Ada", {})

    assert repository.games([ada], Language.ENGLISH, 1) == []
    assert repository.not_counted_games([ada], 1) == 0


def test_the_last_counts_give_the_average_completion(session: Session) -> None:
    ada = _add_account(session, "Ada", {
        CIV: {"a": UNLOCKED, "b": None, "dlc": UNLOCKED, "gone": UNLOCKED},
        FEZ: {"a": None},
        ABZU: {},
        RAFT: None,
    })
    service = CompletionHistoryService(CompletionHistoryRepository(session), 5, TODAY)

    history = service.account(ada, Language.ENGLISH)
    summary = AccountStatsRepository(session).summary(ada)

    [line] = history.lines
    rates = [game.unlocked[-1] / game.achievements[-1] for game in line.games]
    assert rates == [0.75, 0.5]
    assert summary is not None
    assert summary.progress is not None
    assert summary.progress.average_completion == pytest.approx(100 * sum(rates) / len(rates))
    assert summary.games is not None
    assert history.not_counted_games == summary.games.not_counted == 1


def test_the_last_counts_of_a_group_give_its_average_completion(session: Session) -> None:
    ada = _add_account(session, "Ada", {CIV: {"a": UNLOCKED, "b": None}, FEZ: {"a": None}, RAFT: {"a": UNLOCKED}})
    ben = _add_account(session, "Ben", {CIV: {"a": None, "dlc": UNLOCKED}, FEZ: None})
    service = CompletionHistoryService(CompletionHistoryRepository(session), 5, TODAY)

    history = service.group([ada, ben], Language.ENGLISH)
    [figures] = GroupStatsRepository(session).figures([[ada, ben]])

    [of_group] = [line for line in history.lines if line.account_id is None]
    rates = [game.unlocked[-1] / game.achievements[-1] for game in of_group.games]
    # Raft is only Ada's
    assert rates == [0.75, 0.5]
    assert figures.completion is not None
    assert figures.completion.average == pytest.approx(100 * sum(rates) / len(rates))
