"""AvailableSinceRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from datetime import UTC, date, datetime, timedelta
from typing import Optional

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.available_since_dto import UpdateValues
from achievements_analyser.core.game_dto import AchievementText
from achievements_analyser.core.game_enums import AvailableSinceBasis, Language
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.available_since_models import AchievementUpdate
from achievements_analyser.database.models.game_models import Achievement
from achievements_analyser.database.models.user_models import WebUser
from achievements_analyser.database.repositories.available_since_repository import AvailableSinceRepository
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

APP_ID = 289070
OTHER_APP_ID = 236850
IMPORTED = datetime(2026, 12, 1, 12, tzinfo=UTC)
VALUES = UpdateValues(available_since=date(2018, 5, 1), name="Patch 2", source=None)


def _achievement(api_name: str, position: int, seen: Optional[datetime] = IMPORTED, archived: bool = False) -> Achievement:
    texts = {Language.ENGLISH: AchievementText(api_name.upper(), f"Do {api_name}")}
    achievement = make_achievement(api_name, display_order=position, archived=archived, texts=texts)
    achievement.first_seen_at = seen
    return achievement


@pytest.fixture
def user_id(session: Session) -> int:
    user = WebUser(username="alice", password="hash", active=True, fs_uniquifier="alice")
    session.add(user)
    session.flush()
    return user.id


@pytest.fixture
def game(session: Session) -> None:
    """base1, dlc1, base2 in Steam's order, "late" added after the first import, "gone" archived, and a second game."""
    base = make_set(
        names={Language.ENGLISH: ""},
        achievements=[
            _achievement("base1", 0),
            _achievement("base2", 2),
            _achievement("late", 3, seen=IMPORTED + timedelta(days=2)),
            _achievement("gone", 4, archived=True),
        ],
    )
    dlc = make_set(1, dlc_app_id=645402, display_order=1, names={Language.ENGLISH: "Rise and Fall"}, achievements=[_achievement("dlc1", 1)])
    # 5:00 in UTC, however the database session shows it
    dlc.dlc_release_date = datetime(2018, 2, 8, 5, tzinfo=UTC)
    empty = make_set(2, dlc_app_id=1, display_order=2, names={Language.ENGLISH: "Empty"})
    civ = make_game(APP_ID, release_date=datetime(2016, 10, 21, tzinfo=UTC), names={Language.ENGLISH: "Civ"}, sets=[base, dlc, empty])
    session.add_all([civ, make_game(OTHER_APP_ID, sets=[make_set(achievements=[_achievement("base1", 0)])])])
    session.flush()


def _add_unlocks(session: Session, name: str, public: bool, **unlocks: Optional[datetime]) -> None:
    session.add(PlayerAccount(
        platform=Platform.STEAM, external_id=name, name=name, display_name=name, is_public=public,
        owned_games=[OwnedGame(app_id=APP_ID, playtime_minutes=1, unlocked_achievements=[
            UnlockedAchievement(api_name=api_name, unlocked_at=unlocked_at) for api_name, unlocked_at in unlocks.items()
        ])],
    ))
    session.flush()


@pytest.mark.usefixtures("game")
def test_the_game_with_every_known_date(session: Session, user_id: int) -> None:
    repository = AvailableSinceRepository(session)
    _add_unlocks(session, "Ada", True, base1=datetime(2016, 11, 2, tzinfo=UTC), base2=None, dlc1=datetime(2018, 2, 9, tzinfo=UTC))
    # Private accounts count too
    _add_unlocks(session, "Ben", False, dlc1=datetime(2018, 2, 7, 23, tzinfo=UTC))
    update_id = repository.add_update(APP_ID, VALUES, user_id)
    repository.assign(APP_ID, update_id, ["base2"])

    game = repository.game(APP_ID, Language.GERMAN)

    assert game is not None
    assert (game.app_id, game.name, game.game_release) == (APP_ID, "Civ", date(2016, 10, 21))
    assert [(s.set_id, s.name, s.dlc_app_id, s.dlc_release) for s in game.sets] == [
        (0, "", None, None), (1, "Rise and Fall", 645402, date(2018, 2, 8))
    ]
    assert [(u.update_id, u.available_since, u.name, u.source) for u in game.updates] == [(update_id, date(2018, 5, 1), "Patch 2", None)]
    assert [(a.api_name, a.set_id, a.update_id, a.first_seen, a.first_unlock, a.available_since, a.basis, a.undated) for a in game.achievements] == [
        ("base1", 0, None, None, date(2016, 11, 2), date(2016, 10, 21), AvailableSinceBasis.GAME_RELEASE, True),
        ("dlc1", 1, None, None, date(2018, 2, 7), date(2018, 2, 7), AvailableSinceBasis.FIRST_UNLOCK, False),
        ("base2", 0, update_id, None, None, date(2018, 5, 1), AvailableSinceBasis.ENTERED, False),
        ("late", 0, None, date(2026, 12, 3), None, date(2026, 12, 3), AvailableSinceBasis.FIRST_SEEN, False),
    ]
    assert (game.achievements[0].name, game.achievements[0].description) == ("BASE1", "Do base1")


@pytest.mark.usefixtures("game")
def test_every_known_first_seen_counts_if_the_game_is_older_than_the_column(session: Session) -> None:
    session.get_one(Achievement, (APP_ID, "base1")).first_seen_at = None
    session.flush()

    game = AvailableSinceRepository(session).game(APP_ID, Language.ENGLISH)

    assert game is not None
    assert {a.api_name: a.first_seen for a in game.achievements} == {
        "base1": None, "dlc1": date(2026, 12, 1), "base2": date(2026, 12, 1), "late": date(2026, 12, 3)
    }


@pytest.mark.usefixtures("game")
def test_the_original_release_comes_first(session: Session) -> None:
    game = make_game(1, release_date=datetime(2020, 1, 1, tzinfo=UTC), names={Language.ENGLISH: "Left early access"})
    game.original_release_date = datetime(2018, 1, 1, tzinfo=UTC)
    session.add(game)
    session.flush()

    answer = AvailableSinceRepository(session).game(1, Language.ENGLISH)

    assert answer is not None
    assert (answer.game_release, answer.sets, answer.achievements) == (date(2018, 1, 1), [], [])


@pytest.mark.usefixtures("game")
def test_unknown_game(session: Session) -> None:
    repository = AvailableSinceRepository(session)

    assert repository.game(404, Language.ENGLISH) is None
    assert not repository.lock_game(404)
    assert repository.lock_game(APP_ID)


@pytest.mark.usefixtures("game")
def test_known_achievements_leaves_out_archived_ones(session: Session) -> None:
    assert AvailableSinceRepository(session).known_achievements(APP_ID, ["base1", "gone", "x"]) == {"base1"}


@pytest.mark.usefixtures("game")
def test_find_update_compares_missing_texts_too(session: Session, user_id: int) -> None:
    repository = AvailableSinceRepository(session)
    update_id = repository.add_update(APP_ID, VALUES, user_id)

    assert repository.find_update(APP_ID, VALUES) == update_id
    assert repository.find_update(APP_ID, UpdateValues(VALUES.available_since, "Patch 2", "SteamDB")) is None
    assert repository.find_update(APP_ID, UpdateValues(VALUES.available_since, None, None)) is None
    assert repository.find_update(OTHER_APP_ID, VALUES) is None
    assert repository.has_update(APP_ID, update_id)
    assert not repository.has_update(OTHER_APP_ID, update_id)


def _assigned(session: Session) -> dict[str, Optional[int]]:
    game = AvailableSinceRepository(session).game(APP_ID, Language.ENGLISH)
    assert game is not None
    return {achievement.api_name: achievement.update_id for achievement in game.achievements if achievement.update_id is not None}


@pytest.mark.usefixtures("game")
def test_assigning_moving_and_removing(session: Session, user_id: int) -> None:
    repository = AvailableSinceRepository(session)
    first = repository.add_update(APP_ID, VALUES, user_id)
    second = repository.add_update(APP_ID, UpdateValues(date(2019, 1, 1), None, None), user_id)
    elsewhere = repository.add_update(OTHER_APP_ID, VALUES, user_id)
    repository.assign(OTHER_APP_ID, elsewhere, ["base1"])

    repository.assign(APP_ID, first, ["base1", "base2"])
    repository.assign(APP_ID, second, ["base2", "late"])
    assert _assigned(session) == {"base1": first, "base2": second, "late": second}

    repository.move_achievements(APP_ID, from_update=second, to_update=first)
    repository.unassign(APP_ID, ["base1"])
    assert _assigned(session) == {"base2": first, "late": first}

    repository.delete_empty_updates(APP_ID)
    assert set(session.scalars(select(AchievementUpdate.id))) == {first, elsewhere}

    repository.delete_update(first)
    assert _assigned(session) == {}


@pytest.mark.usefixtures("game")
def test_changing_an_update_notes_who(session: Session, user_id: int) -> None:
    repository = AvailableSinceRepository(session)
    update_id = repository.add_update(APP_ID, VALUES, user_id)
    bob = WebUser(username="bob", password="hash", active=True, fs_uniquifier="bob")
    session.add(bob)
    session.flush()

    repository.change_update(update_id, UpdateValues(date(2018, 5, 2), None, "https://example.org"), bob.id)

    session.expire_all()
    stored = session.get_one(AchievementUpdate, update_id)
    assert (stored.available_since, stored.name, stored.source, stored.entered_by) == (date(2018, 5, 2), None, "https://example.org", bob.id)
