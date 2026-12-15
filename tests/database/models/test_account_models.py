"""Tests against a real PostgreSQL test container (see conftest.py). Needs Docker."""

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import AchievementsStatus, Platform
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.game_models import (
    Game,
)
from tests.factories import make_achievement

pytestmark = pytest.mark.db


def test_platform_enum_in_database_matches_python_enum(session: Session):
    """Fails if a Platform member was added without the ALTER TYPE migration (Alembic does not detect this)."""
    in_database = session.scalars(text("SELECT unnest(enum_range(NULL::platform))::text")).all()
    assert in_database == [member.value for member in Platform]


def test_achievements_status_enum_in_database_matches_python_enum(session: Session):
    """Fails if an AchievementsStatus member was added without the ALTER TYPE migration (Alembic does not detect this)."""
    in_database = session.scalars(text("SELECT unnest(enum_range(NULL::achievements_status))::text")).all()
    assert in_database == [member.value for member in AchievementsStatus]


def test_account_owns_game_with_unlocked_achievement(session: Session, ck3_game: Game):
    session.add(ck3_game)
    # OwnedGame has no ORM relationship to Game, so the game is written first instead of relying on the flush order
    session.flush()
    session.add(
        PlayerAccount(
            platform=Platform.STEAM,
            external_id="76561198000000003",
            name="Dave",
            display_name="Dave6767",
            is_public=True,
            owned_games=[
                OwnedGame(
                    app_id=1158310,
                    playtime_minutes=600,
                    unlocked_achievements=[UnlockedAchievement(api_name="fp1_01_achievement", unlocked_at=None)],
                )
            ],
        )
    )
    session.commit()

    [unlock] = session.scalars(select(UnlockedAchievement)).all()
    assert unlock.owned_game.account.display_name == "Dave6767"
    assert session.scalars(text("SELECT platform::text FROM player_account")).all() == ["steam"]


def test_account_achievement_view_shows_unlocked_and_open_achievements(session: Session, ck3_game: Game):
    ck3_game.sets[0].achievements.append(
        make_achievement("base_open", global_percent=80.0)
    )
    ck3_game.sets[0].achievements.append(
        make_achievement("base_archived", archived=True, global_percent=1.0)
    )
    session.add(ck3_game)
    session.flush()
    account = PlayerAccount(
        platform=Platform.STEAM, external_id="76561198000000003", name="Dave", display_name="Dave6767", is_public=True,
        owned_games=[
            OwnedGame(
                app_id=1158310,
                playtime_minutes=600,
                achievements_playtime=600,
                unlocked_achievements=[UnlockedAchievement(api_name="fp1_01_achievement", unlocked_at=None)],
            )
        ],
    )
    session.add(account)
    session.flush()

    rows = session.execute(
        text("SELECT api_name, unlocked, unlocks_known FROM account_achievement WHERE account_id = :id ORDER BY api_name"),
        {"id": account.id},
    ).all()

    # The archived achievement is left out
    assert [tuple(row) for row in rows] == [("base_open", False, True), ("fp1_01_achievement", True, True)]


def test_account_achievement_view_marks_unknown_unlocks(session: Session, ck3_game: Game):
    session.add(ck3_game)
    session.flush()
    account = PlayerAccount(
        platform=Platform.STEAM, external_id="76561198000000003", name="Dave", display_name="Dave6767", is_public=True,
        owned_games=[OwnedGame(app_id=1158310, playtime_minutes=0)],  # never played, unlocks never fetched
    )
    session.add(account)
    session.flush()

    rows = session.execute(
        text("SELECT unlocked, unlocks_known FROM account_achievement WHERE account_id = :id"), {"id": account.id}
    ).all()

    assert [tuple(row) for row in rows] == [(False, False)]
