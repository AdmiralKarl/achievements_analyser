"""The entered dates of achievements against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from datetime import date

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.database.models.available_since_models import AchievementAvailableSince, AchievementUpdate
from achievements_analyser.database.models.game_models import Achievement, Game
from achievements_analyser.database.models.user_models import WebUser
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

APP_ID = 236850
OTHER_APP_ID = 1158310


@pytest.fixture
def user_id(session: Session) -> int:
    user = WebUser(username="alice", password="hash", active=True, fs_uniquifier="alice")
    session.add(user)
    session.flush()
    return user.id


@pytest.fixture
def update_id(session: Session, user_id: int) -> int:
    """An update of the game APP_ID with the achievements "a" and "b"; OTHER_APP_ID has an achievement "c"."""
    session.add_all([
        make_game(APP_ID, sets=[make_set(achievements=[make_achievement("a"), make_achievement("b")])]),
        make_game(OTHER_APP_ID, sets=[make_set(achievements=[make_achievement("c")])]),
    ])
    session.flush()
    update = AchievementUpdate(app_id=APP_ID, available_since=date(2014, 10, 27), name="1.8", source=None, entered_by=user_id)
    session.add(update)
    session.flush()
    session.add_all(AchievementAvailableSince(app_id=APP_ID, api_name=name, update_id=update.id) for name in ("a", "b"))
    session.flush()
    return update.id


def _dated(session: Session) -> list[str]:
    return list(session.scalars(select(AchievementAvailableSince.api_name).order_by(AchievementAvailableSince.api_name)))


def test_an_achievement_cannot_belong_to_an_update_of_another_game(session: Session, update_id: int) -> None:
    session.add(AchievementAvailableSince(app_id=OTHER_APP_ID, api_name="c", update_id=update_id))

    with pytest.raises(IntegrityError, match="fk_achievement_available_since_app_id_achievement_update"):
        session.flush()


# Plain SQL in the tests below, so the database's ON DELETE rules do the work


def test_an_update_outlives_the_user_who_entered_it(session: Session, update_id: int, user_id: int) -> None:
    session.execute(delete(WebUser).where(WebUser.id == user_id))

    assert session.execute(select(AchievementUpdate.id, AchievementUpdate.entered_by)).all() == [(update_id, None)]
    assert _dated(session) == ["a", "b"]


def test_deleting_an_update_leaves_its_achievements_without_a_date(session: Session, update_id: int) -> None:
    session.execute(delete(AchievementUpdate).where(AchievementUpdate.id == update_id))

    assert _dated(session) == []
    assert set(session.scalars(select(Achievement.api_name))) == {"a", "b", "c"}


def test_deleting_an_achievement_deletes_its_date(session: Session, update_id: int) -> None:
    session.execute(delete(Achievement).where(Achievement.api_name == "a"))

    assert _dated(session) == ["b"]


def test_deleting_a_game_deletes_its_updates_and_dates(session: Session, update_id: int) -> None:
    session.execute(delete(Game).where(Game.app_id == APP_ID))

    assert session.scalars(select(AchievementUpdate.id)).all() == []
    assert _dated(session) == []
