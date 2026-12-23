"""The dates of achievements against a real PostgreSQL test container (see conftest.py). Needs Docker.

The rules for a single game are tested in tests/database/repositories/test_available_since_repository.py.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Final, Optional

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.available_since_dto import AvailableSinceSources
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.available_since_models import AchievementAvailableSince, AchievementUpdate
from achievements_analyser.database.models.game_models import Achievement, Game
from achievements_analyser.database.queries.achievement_dates import achievement_date_columns, available_since_sources
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

EARLY, LATE, OTHER = 10, 20, 30
IMPORTED: Final = datetime(2026, 12, 1, 12, tzinfo=UTC)


def _achievement(api_name: str, seen: datetime) -> Achievement:
    achievement = make_achievement(api_name)
    achievement.first_seen_at = seen
    return achievement


def _game(app_id: int, released: Optional[datetime], imported: datetime) -> Game:
    """Every game has the same names: "a" from its first import, "b" from a day later."""
    achievements = [_achievement("a", imported), _achievement("b", imported + timedelta(days=1))]
    return make_game(app_id, release_date=released, sets=[make_set(achievements=achievements)])


def test_several_games_do_not_mix(session: Session) -> None:
    session.add_all([
        _game(EARLY, datetime(2015, 1, 1, tzinfo=UTC), IMPORTED),
        _game(LATE, None, IMPORTED + timedelta(days=10)),
        _game(OTHER, None, IMPORTED),
    ])
    # The models have no relationship to the game, so SQLAlchemy does not know that it comes first
    session.flush()
    update = AchievementUpdate(app_id=LATE, available_since=date(2020, 5, 1))
    session.add(update)
    session.flush()
    unlocked_at = datetime(2021, 3, 4, tzinfo=UTC)
    session.add(PlayerAccount(
        platform=Platform.STEAM, external_id="1", name="Ada", display_name="Ada", is_public=True,
        owned_games=[OwnedGame(app_id=EARLY, playtime_minutes=1, unlocked_achievements=[UnlockedAchievement(api_name="a", unlocked_at=unlocked_at)])],
    ))
    session.add(AchievementAvailableSince(app_id=LATE, api_name="a", update_id=update.id))
    session.flush()

    rows = session.execute(achievement_date_columns([EARLY, LATE])).all()

    assert {(row.app_id, row.api_name): available_since_sources(row) for row in rows} == {
        (EARLY, "a"): AvailableSinceSources(None, None, None, date(2015, 1, 1), date(2021, 3, 4)),
        (EARLY, "b"): AvailableSinceSources(None, None, date(2026, 12, 2), date(2015, 1, 1), None),
        (LATE, "a"): AvailableSinceSources(date(2020, 5, 1), None, None, None, None),
        (LATE, "b"): AvailableSinceSources(None, None, date(2026, 12, 12), None, None),
    }


def test_no_games(session: Session) -> None:
    assert session.execute(achievement_date_columns([])).all() == []
