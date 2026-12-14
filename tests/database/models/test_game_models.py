"""Tests against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from datetime import UTC, datetime

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from achievements_analyser.core.game_dto import AchievementText
from achievements_analyser.core.game_enums import AchievementsStatus, AppType, Language, Platform, SkipReason
from achievements_analyser.database.models.all_models import ALL_METADATA
from achievements_analyser.database.models.game_models import (
    Achievement,
    AchievementSet,
    AchievementSetTranslation,
    AchievementTranslation,
    Base,
    Game,
    GameTranslation,
    OwnedGame,
    PlayerAccount,
    UnlockedAchievement,
)
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

ALL_MODELS = (Game, GameTranslation, AchievementSet, AchievementSetTranslation, Achievement, AchievementTranslation)


def _ck3_sample() -> Game:
    far_from_home = make_achievement(
        "fp1_01_achievement",
        global_percent=4.2,
        texts={Language.ENGLISH: AchievementText("Far from Home", "…"), Language.GERMAN: AchievementText("Fern der Heimat", "…")},
    )
    northern_lords = make_set(1, dlc_app_id=1303183, names={Language.ENGLISH: "Northern Lords"}, achievements=[far_from_home])
    return make_game(
        1158310,
        release_date=datetime(2020, 9, 1, tzinfo=UTC),
        names={Language.ENGLISH: "Crusader Kings III"},
        schema_version=34,
        schema_hash=3659228068,
        sets=[make_set(names={Language.ENGLISH: ""}), northern_lords],
    )


def _row_count(session: Session, model: type[Base]) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_migrations_match_models(session: Session):
    """Fails if a model was changed without a matching migration (like `alembic check`)."""
    differences = compare_metadata(MigrationContext.configure(session.connection()), ALL_METADATA)
    assert differences == []


def test_language_enum_in_database_matches_python_enum(session: Session):
    """Fails if a Language member was added without the ALTER TYPE migration (Alembic does not detect this)."""
    in_database = session.scalars(text("SELECT unnest(enum_range(NULL::language))::text")).all()
    assert in_database == [member.value for member in Language]


def test_app_type_enum_in_database_matches_python_enum(session: Session):
    """Fails if an AppType member was added without the ALTER TYPE migration (Alembic does not detect this)."""
    in_database = session.scalars(text("SELECT unnest(enum_range(NULL::app_type))::text")).all()
    assert in_database == [member.value for member in AppType]


def test_database_rejects_unsupported_app_type(session: Session):
    with pytest.raises(DBAPIError, match="invalid input value for enum app_type"):
        session.execute(
            text(
                "INSERT INTO game (app_id, app_type, is_early_access, schema_version, schema_hash) "
                "VALUES (440820, 'music', false, 1, 1)"
            )
        )


@pytest.mark.parametrize(("schema_version", "schema_hash"), [("1", "NULL"), ("NULL", "1")])
def test_database_rejects_half_a_schema_state(session: Session, schema_version: str, schema_hash: str):
    with pytest.raises(DBAPIError, match="ck_game_schema_state"):
        session.execute(
            text(
                "INSERT INTO game (app_id, app_type, is_early_access, schema_version, schema_hash) "
                f"VALUES (294100, 'game', false, {schema_version}, {schema_hash})"
            )
        )


def test_skip_reason_enum_in_database_matches_python_enum(session: Session):
    """Fails if a SkipReason member was added without the ALTER TYPE migration (Alembic does not detect this)."""
    in_database = session.scalars(text("SELECT unnest(enum_range(NULL::skip_reason))::text")).all()
    assert in_database == [member.value for member in SkipReason]


def test_platform_enum_in_database_matches_python_enum(session: Session):
    """Fails if a Platform member was added without the ALTER TYPE migration (Alembic does not detect this)."""
    in_database = session.scalars(text("SELECT unnest(enum_range(NULL::platform))::text")).all()
    assert in_database == [member.value for member in Platform]


def test_achievements_status_enum_in_database_matches_python_enum(session: Session):
    """Fails if an AchievementsStatus member was added without the ALTER TYPE migration (Alembic does not detect this)."""
    in_database = session.scalars(text("SELECT unnest(enum_range(NULL::achievements_status))::text")).all()
    assert in_database == [member.value for member in AchievementsStatus]


def test_account_owns_game_with_unlocked_achievement(session: Session):
    session.add(_ck3_sample())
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


def test_account_achievement_view_shows_unlocked_and_open_achievements(session: Session):
    sample = _ck3_sample()
    sample.sets[0].achievements.append(
        make_achievement("base_open", global_percent=80.0)
    )
    sample.sets[0].achievements.append(
        make_achievement("base_archived", archived=True, global_percent=1.0)
    )
    session.add(sample)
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


def test_account_achievement_view_marks_unknown_unlocks(session: Session):
    session.add(_ck3_sample())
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


def test_achievement_is_linked_to_set_game_and_translations(session: Session):
    session.add(_ck3_sample())
    session.commit()

    achievement = session.get_one(Achievement, (1158310, "fp1_01_achievement"))
    assert achievement.set_id == 1
    assert achievement.achievement_set.dlc_app_id == 1303183
    assert achievement.achievement_set.game.translations[0].name == "Crusader Kings III"
    assert {t.language: t.display_name for t in achievement.translations} == {
        Language.ENGLISH: "Far from Home",
        Language.GERMAN: "Fern der Heimat",
    }


def test_language_is_stored_as_steam_name(session: Session):
    session.add(_ck3_sample())
    session.commit()

    stored = session.scalars(text("SELECT DISTINCT language::text FROM achievement_translation ORDER BY 1")).all()
    assert stored == ["english", "german"]


def test_database_rejects_unknown_language(session: Session):
    session.add(_ck3_sample())
    session.commit()

    with pytest.raises(DBAPIError, match="invalid input value for enum language"):
        session.execute(
            text(
                "INSERT INTO achievement_translation (app_id, api_name, language, display_name, description) "
                "VALUES (1158310, 'fp1_01_achievement', 'french', 'x', 'x')"
            )
        )


def test_deleting_game_in_orm_removes_everything(session: Session):
    session.add(_ck3_sample())
    session.commit()

    session.delete(session.get_one(Game, 1158310))
    session.commit()

    assert all(_row_count(session, model) == 0 for model in ALL_MODELS)


def test_deleting_game_in_sql_cascades_in_database(session: Session):
    """ON DELETE CASCADE must also work for deletes that bypass the ORM."""
    session.add(_ck3_sample())
    session.commit()

    session.execute(text("DELETE FROM game WHERE app_id = 1158310"))
    session.expire_all()

    assert all(_row_count(session, model) == 0 for model in ALL_MODELS)
