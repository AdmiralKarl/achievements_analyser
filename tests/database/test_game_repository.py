"""GameRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from collections.abc import Iterator
from dataclasses import replace

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from achievements_analyser.database.game_repository import GameNotFoundError, GameRepository
from achievements_analyser.database.models import Achievement, AchievementSet, AchievementTranslation, Game
from achievements_analyser.game_dto import AchievementSchema, AchievementSetSchema, AchievementText, GameSchema, SchemaState
from achievements_analyser.language import Language

pytestmark = pytest.mark.db

APP_ID = 1158310

BASE_SET = AchievementSetSchema(set_id=0, dlc_app_id=None, archived=False, names={Language.ENGLISH: "", Language.GERMAN: ""})
DLC_SET = AchievementSetSchema(
    set_id=1, dlc_app_id=1303183, archived=False, names={Language.ENGLISH: "Northern Lords", Language.GERMAN: "Nordmänner"}
)


def _achievement(api_name: str, set_id: int = 0, percent: float = 50.0, name: str = "Name") -> AchievementSchema:
    return AchievementSchema(
        api_name=api_name,
        set_id=set_id,
        hidden=False,
        archived=False,
        icon_url=f"{api_name}.jpg",
        icon_gray_url=f"{api_name}_gray.jpg",
        global_percent=percent,
        texts={Language.ENGLISH: AchievementText(name, "desc"), Language.GERMAN: AchievementText(f"{name} (de)", "Beschr.")},
    )


def _schema(*achievements: AchievementSchema, sets: tuple[AchievementSetSchema, ...] = (BASE_SET,)) -> GameSchema:
    return GameSchema(app_id=APP_ID, schema_version=1, schema_hash=111, sets=sets, achievements=achievements)


@pytest.fixture
def statements(session: Session) -> Iterator[list[str]]:
    """Every SQL statement sent to the database while the test runs."""
    sent: list[str] = []
    connection = session.connection()

    def _record(_conn, _cursor, statement, _parameters, _context, _executemany) -> None:
        sent.append(statement)

    event.listen(connection, "before_cursor_execute", _record)
    yield sent
    event.remove(connection, "before_cursor_execute", _record)


def test_new_game_is_created_with_sets_achievements_and_translations(session: Session):
    GameRepository(session).save_game_schema(_schema(_achievement("a"), _achievement("b")))

    game = session.get_one(Game, APP_ID)
    assert [achievement_set.set_id for achievement_set in game.sets] == [0]
    assert sorted(achievement.api_name for achievement in game.sets[0].achievements) == ["a", "b"]
    assert (game.schema_version, game.schema_hash) == (1, 111)
    # now() is the start of the transaction, the same moment the database used for the insert
    assert game.last_fetched_at == session.scalar(select(func.now()))
    assert session.scalar(select(func.count()).select_from(AchievementTranslation)) == 4


def test_update_changes_rows_in_place_without_deleting(session: Session, statements: list[str]):
    repository = GameRepository(session)
    repository.save_game_schema(_schema(_achievement("a", percent=50.0, name="Old")))
    session.expire_all()
    statements.clear()

    updated = replace(_schema(_achievement("a", percent=61.5, name="New")), schema_version=2)
    repository.save_game_schema(updated)

    assert not [s for s in statements if s.lstrip().upper().startswith("DELETE")]
    achievement = session.get_one(Achievement, (APP_ID, "a"))
    assert achievement.global_percent == 61.5
    assert {t.language: t.display_name for t in achievement.translations} == {Language.ENGLISH: "New", Language.GERMAN: "New (de)"}
    assert session.get_one(Game, APP_ID).schema_version == 2


def test_same_schema_twice_only_refreshes_last_fetched_at(session: Session, statements: list[str]):
    repository = GameRepository(session)
    schema = _schema(_achievement("a"), _achievement("b"))
    repository.save_game_schema(schema)
    session.expire_all()
    statements.clear()

    repository.save_game_schema(schema)

    writes = [s for s in statements if s.lstrip().upper().startswith(("UPDATE", "INSERT", "DELETE"))]
    assert len(writes) == 1
    assert " ".join(writes[0].split()).startswith("UPDATE game SET last_fetched_at=now() WHERE")


def test_retrofitted_sets_move_achievements_and_keep_translations(session: Session, statements: list[str]):
    """An old game without sets later gets a DLC set; the achievement moves from set 0 to set 1."""
    repository = GameRepository(session)
    repository.save_game_schema(_schema(_achievement("a"), _achievement("dlc_1")))
    session.expire_all()
    statements.clear()

    retrofitted = _schema(_achievement("a"), _achievement("dlc_1", set_id=1), sets=(BASE_SET, DLC_SET))
    repository.save_game_schema(retrofitted)

    assert not [s for s in statements if s.lstrip().upper().startswith("DELETE")]
    moved = session.get_one(Achievement, (APP_ID, "dlc_1"))
    assert moved.set_id == 1
    assert moved.achievement_set.dlc_app_id == 1303183
    assert len(moved.translations) == 2
    dlc_set = session.get_one(AchievementSet, (APP_ID, 1))
    assert {t.language: t.name for t in dlc_set.translations} == {Language.ENGLISH: "Northern Lords", Language.GERMAN: "Nordmänner"}


def test_achievements_missing_from_steam_are_kept(session: Session):
    repository = GameRepository(session)
    repository.save_game_schema(_schema(_achievement("a"), _achievement("gone")))

    repository.save_game_schema(_schema(_achievement("a")))

    assert session.get(Achievement, (APP_ID, "gone")) is not None


def test_archived_flag_is_updated(session: Session):
    repository = GameRepository(session)
    repository.save_game_schema(_schema(_achievement("a")))

    repository.save_game_schema(_schema(replace(_achievement("a"), archived=True)))

    assert session.get_one(Achievement, (APP_ID, "a")).archived is True


def test_schema_state_of_stored_and_unknown_game(session: Session):
    repository = GameRepository(session)
    assert repository.get_schema_state(APP_ID) is None

    repository.save_game_schema(_schema(_achievement("a")))

    assert repository.get_schema_state(APP_ID) == SchemaState(schema_version=1, schema_hash=111)


def test_update_percentages_touches_only_percentages_and_last_fetched_at(session: Session, statements: list[str]):
    repository = GameRepository(session)
    repository.save_game_schema(_schema(_achievement("a", percent=50.0), _achievement("b", percent=10.0)))
    session.expire_all()
    statements.clear()

    repository.update_percentages(APP_ID, {"a": 61.5, "b": 10.0})

    writes = [" ".join(s.split()) for s in statements if s.lstrip().upper().startswith(("UPDATE", "INSERT", "DELETE"))]
    # Only the changed percentage of "a" and the timestamp; nothing about sets or translations
    assert len(writes) == 2
    assert any(w.startswith("UPDATE achievement SET global_percent=") for w in writes)
    assert any(w.startswith("UPDATE game SET last_fetched_at=now() WHERE") for w in writes)
    assert session.get_one(Achievement, (APP_ID, "a")).global_percent == 61.5


def test_update_percentages_of_unknown_game_raises(session: Session):
    with pytest.raises(GameNotFoundError):
        GameRepository(session).update_percentages(APP_ID, {"a": 1.0})
