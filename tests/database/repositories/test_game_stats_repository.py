"""GameStatsRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from datetime import UTC, datetime
from typing import Final

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.game_stats_dto import GameNames, NamedAchievement, RarestAchievement
from achievements_analyser.core.account_enums import AchievementsStatus, Platform
from achievements_analyser.core.game_dto import AchievementText
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.game_models import Achievement
from achievements_analyser.database.repositories.game_stats_repository import GameStatsRepository
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

APP_ID: Final = 620
FETCHED_AT: Final = datetime(2026, 11, 1, tzinfo=UTC)
UNLOCKED_AT: Final = datetime(2026, 10, 3, 12, 30, tzinfo=UTC)


def _add_portal(session: Session) -> None:
    """Portal 2 like on Steam: an empty default set, then "Single Player" (order 0) and "Cooperative" (order 1).

    Single player: wake (order 0), laser (order 1), old (no order yet), gone (archived). Cooperative: coop (2.0 %).
    """
    texts = {Language.ENGLISH: AchievementText("Wake Up Call", "Survive"), Language.GERMAN: AchievementText("Weckruf", "Überlebe")}
    single = make_set(
        2,
        display_order=0,
        names={Language.ENGLISH: "Single Player", Language.GERMAN: "Einzelspieler"},
        achievements=[
            make_achievement("old", global_percent=30.0),
            make_achievement("laser", global_percent=60.0, display_order=1),
            make_achievement("wake", global_percent=70.0, display_order=0, texts=texts),
            make_achievement("gone", global_percent=0.1, archived=True, display_order=2),
        ],
    )
    coop = make_set(1, display_order=1, names={Language.ENGLISH: "Cooperative"}, achievements=[make_achievement("coop", global_percent=2.0, display_order=3)])
    session.add(make_game(APP_ID, names={Language.ENGLISH: "Portal 2"}, is_early_access=False, sets=[make_set(), coop, single]))
    session.flush()


def _add_account(session: Session, name: str, *, is_public: bool = True) -> int:
    account = PlayerAccount(platform=Platform.STEAM, external_id=name, name=name, display_name=name, is_public=is_public, game_details_public=is_public)
    session.add(account)
    session.flush()
    return account.id


def _own(session: Session, account_id: int, *unlocked: str, fetched: bool = True, playtime: int = 1) -> None:
    session.add(
        OwnedGame(
            account_id=account_id,
            app_id=APP_ID,
            playtime_minutes=playtime,
            achievements_playtime=playtime if fetched else None,
            achievements_fetched_at=FETCHED_AT if fetched else None,
            achievements_status=AchievementsStatus.FETCHED if fetched else AchievementsStatus.PENDING,
        )
    )
    session.flush()
    session.add_all(UnlockedAchievement(account_id=account_id, app_id=APP_ID, api_name=name, unlocked_at=UNLOCKED_AT) for name in unlocked)
    session.flush()


def test_unknown_game(session: Session):
    repository = GameStatsRepository(session)

    assert repository.head(APP_ID, Language.ENGLISH) is None
    assert repository.game_exists(APP_ID) is False


def test_names_of_the_games_with_achievements(session: Session):
    def add(app_id: int, names: dict[Language, str], *achievements: Achievement) -> None:
        session.add(make_game(app_id, names=names, sets=[make_set(achievements=list(achievements))]))

    add(30, {Language.ENGLISH: "The Witcher", Language.GERMAN: "Der Hexer"}, make_achievement("a"))
    add(20, {Language.ENGLISH: "Portal"}, make_achievement("a"), make_achievement("b"))
    add(10, {}, make_achievement("a"))
    add(40, {Language.ENGLISH: "Archived"}, make_achievement("a", archived=True))
    add(50, {Language.ENGLISH: "Without"})
    session.flush()

    names = GameStatsRepository(session).names(Language.GERMAN)

    assert names == [GameNames(10, None, None), GameNames(20, "Portal", "Portal"), GameNames(30, "Der Hexer", "The Witcher")]


def test_head_figures_leave_archived_achievements_out(session: Session):
    _add_portal(session)

    head = GameStatsRepository(session).head(APP_ID, Language.GERMAN)

    assert head is not None
    assert (head.app_id, head.name, head.is_early_access) == (APP_ID, "Portal 2", False)  # no German name: English
    figures = head.achievements
    assert (figures.total, figures.archived, figures.sets) == (4, 1, 2)
    assert figures.average_percent == pytest.approx((30.0 + 60.0 + 70.0 + 2.0) / 4)
    assert figures.rarest == RarestAchievement(2.0, 1, NamedAchievement("coop", None, "coop.jpg"))


def test_rarest_shared_by_several_has_no_name(session: Session):
    achievements = [make_achievement("a", global_percent=1.5), make_achievement("b", global_percent=1.5), make_achievement("c", global_percent=9.0)]
    session.add(make_game(APP_ID, sets=[make_set(achievements=achievements)]))
    session.flush()

    head = GameStatsRepository(session).head(APP_ID, Language.ENGLISH)

    assert head is not None
    assert head.achievements.rarest == RarestAchievement(1.5, 2, None)


def test_game_without_achievements_has_no_rarest(session: Session):
    session.add(make_game(APP_ID))
    session.flush()

    head = GameStatsRepository(session).head(APP_ID, Language.ENGLISH)

    assert head is not None
    assert (head.achievements.total, head.achievements.sets, head.achievements.average_percent, head.achievements.rarest) == (0, 0, None, None)


def test_sets_and_achievements_in_steams_order(session: Session):
    _add_portal(session)

    sets = GameStatsRepository(session).achievement_sets(APP_ID, Language.GERMAN)

    # The empty default set is left out; the sets by display_order, not set_id
    assert [(s.set_id, s.name, s.dlc_app_id) for s in sets] == [(2, "Einzelspieler", None), (1, "Cooperative", None)]
    # By display_order; "old" has none yet and comes last; the archived "gone" is left out
    assert [a.api_name for a in sets[0].achievements] == ["wake", "laser", "old"]
    wake = sets[0].achievements[0]
    assert (wake.name, wake.description, wake.global_percent, wake.icon_gray_url) == ("Weckruf", "Überlebe", 70.0, "wake_gray.jpg")


def test_owners_are_public_accounts_with_their_unlocks(session: Session):
    _add_portal(session)
    bob = _add_account(session, "Bob")
    alice = _add_account(session, "Alice")
    never = _add_account(session, "Carol")
    private = _add_account(session, "Grace", is_public=False)
    _add_account(session, "Henry")  # does not own the game
    _own(session, bob, "wake", "gone", playtime=120)
    _own(session, alice)
    _own(session, never, "wake", fetched=False)
    _own(session, private, "wake")

    owners = GameStatsRepository(session).owners(APP_ID)

    # By name; the private account is left out
    assert [owner.name for owner in owners] == ["Alice", "Bob", "Carol"]
    alice_row, bob_row, carol_row = owners
    assert alice_row.unlocks == {}
    # The archived achievement is no unlock
    assert (bob_row.account_id, bob_row.playtime_minutes, bob_row.unlocks) == (bob, 120, {"wake": UNLOCKED_AT})
    # Never fetched: unknown, even with a stored unlock (CONVENTIONS.md §12)
    assert (carol_row.unlocks, carol_row.achievements_status) == (None, AchievementsStatus.PENDING)
    # A group: only its members, and still no private one
    assert GameStatsRepository(session).owners(APP_ID, [bob, private]) == [bob_row]
