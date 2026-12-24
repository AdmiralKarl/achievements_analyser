"""GameRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Optional

import pytest
from sqlalchemy import delete, event, func, literal_column, select, update
from sqlalchemy.orm import Session

from achievements_analyser.core.game_dto import (
    AchievementSchema,
    AchievementSetSchema,
    AchievementText,
    GameSchema,
    GameText,
    SchemaState,
    SkippedApp,
)
from achievements_analyser.core.game_enums import AppType, Language, SkipReason
from achievements_analyser.core.stores import GameNotFoundError
from achievements_analyser.database.models.game_models import (
    Achievement,
    AchievementPercentHistory,
    AchievementSet,
    AchievementTranslation,
    Game,
    SkippedAppRow,
)
from achievements_analyser.database.repositories.game_repository import GameRepository
from tests.factories import (
    APP_ID,
    make_achievement_schema,
    make_game_schema,
    make_game_without_schema,
    make_set_schema,
    make_store_item,
)

pytestmark = pytest.mark.db

BASE_SET = make_set_schema(names={Language.ENGLISH: "", Language.GERMAN: ""})
DLC_SET = make_set_schema(1, dlc_app_id=1303183, names={Language.ENGLISH: "Northern Lords", Language.GERMAN: "Nordmänner"})


def _achievement(api_name: str, set_id: int = 0, percent: float = 50.0, name: str = "Name") -> AchievementSchema:
    """An achievement with texts in English and German."""
    texts = {Language.ENGLISH: AchievementText(name, "desc"), Language.GERMAN: AchievementText(f"{name} (de)", "Beschr.")}
    return make_achievement_schema(api_name, set_id=set_id, global_percent=percent, texts=texts)


def _schema(*achievements: AchievementSchema, sets: tuple[AchievementSetSchema, ...] = (BASE_SET,)) -> GameSchema:
    return make_game_schema(*achievements, schema_hash=111, sets=sets)


# Sent on every write of percentages, however many achievements the game has
HISTORY_WRITES = ["INSERT INTO achievement_percent_history", "UPDATE achievement_percent_history"]

HEADER_URL = "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/1158310/a1/header.jpg?t=1"
STORE_ITEM = make_store_item(
    release_date=datetime(2020, 9, 1, tzinfo=UTC),
    is_early_access=True,
    header_url=HEADER_URL,
    texts={Language.ENGLISH: GameText("Crusader Kings III", "Sequel"), Language.GERMAN: GameText("Crusader Kings III", None)},
)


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


def _age_history(session: Session, days: int = 1) -> None:
    """Move the history into the past. Needed before saving another percentage or set: now() stays the same during a
    test, and the history holds one row per achievement and moment."""
    age = timedelta(days=days)
    session.execute(
        update(AchievementPercentHistory).values(
            first_seen_at=AchievementPercentHistory.first_seen_at - age, last_seen_at=AchievementPercentHistory.last_seen_at - age
        )
    )


def test_new_game_is_created_with_sets_achievements_and_translations(session: Session):
    GameRepository(session).save_game(_schema(_achievement("a"), _achievement("b")), STORE_ITEM)

    game = session.get_one(Game, APP_ID)
    assert [achievement_set.set_id for achievement_set in game.sets] == [0]
    assert sorted(achievement.api_name for achievement in game.sets[0].achievements) == ["a", "b"]
    assert (game.schema_version, game.schema_hash) == (1, 111)
    # now() is the start of the transaction, the same moment the database used for the insert
    assert game.last_fetched_at == session.scalar(select(func.now()))
    assert session.scalar(select(func.count()).select_from(AchievementTranslation)) == 4
    assert (game.app_type, game.release_date, game.original_release_date, game.is_early_access, game.header_url) == (
        AppType.GAME,
        datetime(2020, 9, 1, tzinfo=UTC),
        None,
        True,
        HEADER_URL,
    )
    assert {t.language: (t.name, t.short_description) for t in game.translations} == {
        Language.ENGLISH: ("Crusader Kings III", "Sequel"),
        Language.GERMAN: ("Crusader Kings III", None),
    }


def test_update_changes_rows_in_place_without_deleting(session: Session, statements: list[str]):
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a", percent=50.0, name="Old")), STORE_ITEM)
    _age_history(session)
    session.expire_all()
    statements.clear()

    updated = replace(_schema(_achievement("a", percent=61.5, name="New")), schema_version=2)
    repository.save_game(updated, STORE_ITEM)

    assert not [s for s in statements if s.lstrip().upper().startswith("DELETE")]
    achievement = session.get_one(Achievement, (APP_ID, "a"))
    assert achievement.global_percent == 61.5
    assert {t.language: t.display_name for t in achievement.translations} == {Language.ENGLISH: "New", Language.GERMAN: "New (de)"}
    assert session.get_one(Game, APP_ID).schema_version == 2


def test_same_schema_twice_only_refreshes_the_times(session: Session, statements: list[str]):
    repository = GameRepository(session)
    schema = _schema(_achievement("a"), _achievement("b"))
    repository.save_game(schema, STORE_ITEM)
    session.expire_all()
    statements.clear()

    repository.save_game(schema, STORE_ITEM)

    writes = [" ".join(s.split()) for s in statements if s.lstrip().upper().startswith(("UPDATE", "INSERT", "DELETE"))]
    game, *history = writes
    assert game.startswith("UPDATE game SET last_fetched_at=now(), percentages_checked_at=now() WHERE")
    assert [write.split(" SET ")[0].split(" (")[0] for write in history] == HISTORY_WRITES


def test_retrofitted_sets_move_achievements_and_keep_translations(session: Session, statements: list[str]):
    """An old game without sets later gets a DLC set; the achievement moves from the default set to set 1."""
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a"), _achievement("dlc_1")), STORE_ITEM)
    _age_history(session)
    session.expire_all()
    statements.clear()

    retrofitted = _schema(_achievement("a"), _achievement("dlc_1", set_id=1), sets=(BASE_SET, DLC_SET))
    repository.save_game(retrofitted, STORE_ITEM)

    assert not [s for s in statements if s.lstrip().upper().startswith("DELETE")]
    moved = session.get_one(Achievement, (APP_ID, "dlc_1"))
    assert moved.set_id == 1
    assert moved.achievement_set.dlc_app_id == 1303183
    assert len(moved.translations) == 2
    dlc_set = session.get_one(AchievementSet, (APP_ID, 1))
    assert {t.language: t.name for t in dlc_set.translations} == {Language.ENGLISH: "Northern Lords", Language.GERMAN: "Nordmänner"}


def test_achievements_missing_from_steam_are_kept(session: Session):
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a"), _achievement("gone")), STORE_ITEM)

    repository.save_game(_schema(_achievement("a")), STORE_ITEM)

    assert session.get(Achievement, (APP_ID, "gone")) is not None


def test_archived_flag_is_updated(session: Session):
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a")), STORE_ITEM)

    repository.save_game(_schema(replace(_achievement("a"), archived=True)), STORE_ITEM)

    assert session.get_one(Achievement, (APP_ID, "a")).archived is True


def test_set_display_order_is_updated(session: Session):
    """The developer can reorder the sets (shapez 2: modes, Portal 2: single player before cooperative)."""
    repository = GameRepository(session)
    repository.save_game(_schema(sets=(BASE_SET, DLC_SET)), STORE_ITEM)

    repository.save_game(_schema(sets=(BASE_SET, replace(DLC_SET, display_order=3))), STORE_ITEM)

    assert session.get_one(AchievementSet, (APP_ID, 1)).display_order == 3


def test_schema_state_of_stored_and_unknown_game(session: Session):
    repository = GameRepository(session)
    assert repository.get_schema_state(APP_ID) is None

    repository.save_game(_schema(_achievement("a")), STORE_ITEM)

    assert repository.get_schema_state(APP_ID) == SchemaState(schema_version=1, schema_hash=111)


def test_game_without_schema_is_stored_without_sets(session: Session):
    repository = GameRepository(session)

    repository.save_game(make_game_without_schema(), STORE_ITEM)

    game = session.get_one(Game, APP_ID)
    assert (game.schema_version, game.schema_hash, game.sets) == (None, None, [])
    assert repository.get_schema_state(APP_ID) == SchemaState(schema_version=None, schema_hash=None)


def test_update_percentages_writes_a_few_statements(session: Session, statements: list[str]):
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a", percent=50.0), _achievement("b", percent=10.0)), STORE_ITEM)
    _age_history(session)
    session.expire_all()
    statements.clear()

    repository.update_percentages(APP_ID, {"a": 61.5, "b": 10.0}, {"a": 0, "b": 0}, game_fetched=True)

    writes = [" ".join(s.split()) for s in statements if s.lstrip().upper().startswith(("UPDATE", "INSERT", "DELETE"))]
    # Nothing about sets or translations
    game, achievements, *history = writes
    assert game.startswith("UPDATE game SET last_fetched_at=now(), percentages_checked_at=now() WHERE")
    assert achievements.startswith("UPDATE achievement SET global_percent=")
    assert [write.split(" SET ")[0].split(" (")[0] for write in history] == HISTORY_WRITES
    assert session.get_one(Achievement, (APP_ID, "a")).global_percent == 61.5


def test_update_percentages_alone_leaves_last_fetched_at(session: Session):
    """Otherwise the account sync would never fetch the store data again."""
    _save_full(session, 50.0)
    fetched_at = datetime(2026, 1, 2, tzinfo=UTC)
    session.execute(update(Game).values(last_fetched_at=fetched_at, percentages_checked_at=None))

    GameRepository(session).update_percentages(APP_ID, {"a": 50.0}, {"a": 0}, game_fetched=False)

    times = session.execute(select(Game.last_fetched_at, Game.percentages_checked_at)).one()
    assert tuple(times) == (fetched_at, session.scalar(select(func.now())))


def test_note_percentages_check_sets_only_its_time(session: Session):
    _save_full(session, 50.0)
    fetched_at = datetime(2026, 1, 2, tzinfo=UTC)
    session.execute(update(Game).values(last_fetched_at=fetched_at, percentages_checked_at=None))

    GameRepository(session).note_percentages_check(APP_ID)
    GameRepository(session).note_percentages_check(440)  # not in the database

    times = session.execute(select(Game.last_fetched_at, Game.percentages_checked_at)).one()
    assert tuple(times) == (fetched_at, session.scalar(select(func.now())))


def test_update_percentages_leaves_unchanged_achievements_untouched(session: Session):
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a", percent=50.0), _achievement("b", percent=10.0)), STORE_ITEM)
    _age_history(session)
    # PostgreSQL writes an updated row to a new place, even if its values stay the same
    places = select(Achievement.api_name, literal_column("achievement.ctid::text")).order_by(Achievement.api_name)
    a_before, b_before = session.execute(places).all()

    repository.update_percentages(APP_ID, {"a": 61.5, "b": 10.0}, {"a": 0, "b": 0}, game_fetched=True)

    a_after, b_after = session.execute(places).all()
    assert a_after != a_before
    assert b_after == b_before


def test_update_percentages_warns_about_unknown_achievements(session: Session, caplog: pytest.LogCaptureFixture):
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a", percent=50.0)), STORE_ITEM)
    _age_history(session)

    repository.update_percentages(APP_ID, {"a": 61.5, "new": 1.0}, {"a": 0, "new": 1}, game_fetched=True)

    assert "not in the database: ['new']" in caplog.text
    assert session.scalars(select(Achievement.global_percent)).all() == [61.5]


def _history(session: Session, api_name: str = "a") -> list[tuple[int, int, int, int]]:
    """Set, percent in tenths, and how many days ago the row was first and last seen; oldest first."""
    now = session.scalars(select(func.now())).one()
    rows = session.execute(
        select(
            AchievementPercentHistory.set_id,
            AchievementPercentHistory.percent_tenths,
            AchievementPercentHistory.first_seen_at,
            AchievementPercentHistory.last_seen_at,
        )
        .where(AchievementPercentHistory.app_id == APP_ID, AchievementPercentHistory.api_name == api_name)
        .order_by(AchievementPercentHistory.first_seen_at)
    )
    return [(row.set_id, row.percent_tenths, (now - row.first_seen_at).days, (now - row.last_seen_at).days) for row in rows]


def _save_full(session: Session, percent: float) -> None:
    GameRepository(session).save_game(_schema(_achievement("a", percent=percent)), STORE_ITEM)


def _save_percentages(session: Session, percent: float) -> None:
    GameRepository(session).update_percentages(APP_ID, {"a": percent}, {"a": 0}, game_fetched=True)


@pytest.mark.parametrize("save", [_save_full, _save_percentages])
def test_percent_history_grows_only_with_a_changed_percentage(session: Session, save: Callable[[Session, float], None]):
    _save_full(session, 74.0)
    assert _history(session) == [(0, 740, 0, 0)]

    _age_history(session)
    save(session, 74.0)
    assert _history(session) == [(0, 740, 1, 0)]

    _age_history(session)
    save(session, 74.1)
    assert _history(session) == [(0, 740, 2, 1), (0, 741, 0, 0)]

    # Back to an earlier value: a row of its own, the old one stays closed
    _age_history(session)
    save(session, 74.0)
    assert _history(session) == [(0, 740, 3, 2), (0, 741, 1, 1), (0, 740, 0, 0)]
    assert session.scalar(select(Achievement.global_percent)) == 74.0


def test_percent_history_starts_a_row_when_the_set_changes(session: Session):
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a", percent=5.0)), STORE_ITEM)
    _age_history(session)

    repository.save_game(_schema(_achievement("a", set_id=1, percent=5.0), sets=(BASE_SET, DLC_SET)), STORE_ITEM)

    assert _history(session) == [(0, 50, 1, 1), (1, 50, 0, 0)]


def test_percent_history_leaves_out_achievements_steam_did_not_send(session: Session):
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a"), _achievement("gone")), STORE_ITEM)
    _age_history(session)

    repository.update_percentages(APP_ID, {"a": 50.0}, {"a": 0}, game_fetched=True)
    repository.save_game(_schema(_achievement("a")), STORE_ITEM)

    assert _history(session, "a") == [(0, 500, 1, 0)]
    assert _history(session, "gone") == [(0, 500, 1, 1)]


def test_percent_history_is_deleted_with_the_game(session: Session):
    _save_full(session, 50.0)

    session.execute(delete(Game).where(Game.app_id == APP_ID))

    assert session.scalar(select(func.count()).select_from(AchievementPercentHistory)) == 0


def test_percentages_checked_at_is_set_without_achievements_too(session: Session):
    GameRepository(session).save_game(make_game_without_schema(), STORE_ITEM)

    assert session.scalar(select(Game.percentages_checked_at)) == session.scalar(select(func.now()))


def test_skipped_app_is_saved_updated_and_deleted(session: Session, statements: list[str]):
    repository = GameRepository(session)
    repository.save_skipped_app(SkippedApp(476620, SkipReason.UNSUPPORTED_TYPE, "advertising", achievement_count=25))
    row = session.get_one(SkippedAppRow, 476620)
    assert (row.reason, row.detail, row.achievement_count) == (SkipReason.UNSUPPORTED_TYPE, "advertising", 25)
    assert row.checked_at is not None

    statements.clear()
    repository.save_skipped_app(SkippedApp(476620, SkipReason.STORE_UNAVAILABLE, None, achievement_count=25))
    session.refresh(row)
    assert (row.reason, row.detail) == (SkipReason.STORE_UNAVAILABLE, None)
    # checked_at is set by the database
    assert any("checked_at=now()" in statement for statement in statements)

    statements.clear()
    repository.delete_skipped_app(476620)
    repository.delete_skipped_app(476620)  # a second time does nothing
    assert [statement.split()[0] for statement in statements] == ["DELETE", "DELETE"]
    assert session.get(SkippedAppRow, 476620) is None


def test_update_percentages_fills_a_missing_display_order(session: Session):
    """Achievements stored before migration 0010 have none; the next sync with an unchanged schema adds it."""
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a"), _achievement("b")), STORE_ITEM)
    session.execute(update(Achievement).values(display_order=None))
    session.expire_all()

    repository.update_percentages(APP_ID, {"a": 50.0, "b": 50.0}, {"a": 1, "b": 0}, game_fetched=True)

    assert session.get_one(Achievement, (APP_ID, "a")).display_order == 1
    assert session.get_one(Achievement, (APP_ID, "b")).display_order == 0


def test_display_order_is_saved_and_updated(session: Session):
    repository = GameRepository(session)
    repository.save_game(_schema(replace(_achievement("a"), display_order=0), replace(_achievement("b"), display_order=1)), STORE_ITEM)
    assert session.get_one(Achievement, (APP_ID, "b")).display_order == 1

    repository.save_game(_schema(replace(_achievement("a"), display_order=1), replace(_achievement("b"), display_order=0)), STORE_ITEM)

    assert session.get_one(Achievement, (APP_ID, "a")).display_order == 1
    assert session.get_one(Achievement, (APP_ID, "b")).display_order == 0


def test_new_achievement_gets_internal_key_and_first_seen_at(session: Session):
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a")), STORE_ITEM)
    _age_history(session)
    seen_before = datetime(2026, 1, 2, tzinfo=UTC)
    session.execute(update(Achievement).values(first_seen_at=seen_before))
    session.expire_all()

    repository.save_game(_schema(_achievement("a", percent=61.5), replace(_achievement("new"), internal_key=257)), STORE_ITEM)

    new = session.get_one(Achievement, (APP_ID, "new"))
    # now() is the start of the transaction, the same moment the database used for the insert
    assert (new.internal_key, new.first_seen_at) == (257, session.scalar(select(func.now())))
    assert session.get_one(Achievement, (APP_ID, "a")).first_seen_at == seen_before


def test_full_import_fills_a_missing_internal_key_but_not_first_seen_at(session: Session):
    """Achievements stored before migration 0022 have neither."""
    repository = GameRepository(session)
    schema = _schema(replace(_achievement("a"), internal_key=256))
    repository.save_game(schema, STORE_ITEM)
    session.execute(update(Achievement).values(internal_key=None, first_seen_at=None))
    session.expire_all()

    repository.save_game(schema, STORE_ITEM)
    session.expire_all()

    achievement = session.get_one(Achievement, (APP_ID, "a"))
    assert (achievement.internal_key, achievement.first_seen_at) == (256, None)


def test_update_percentages_of_unknown_game_raises(session: Session):
    with pytest.raises(GameNotFoundError):
        GameRepository(session).update_percentages(APP_ID, {"a": 1.0}, {"a": 0}, game_fetched=True)


def test_store_data_is_updated_in_place(session: Session, statements: list[str]):
    """E.g. the early access ended and the German store got a translated name."""
    repository = GameRepository(session)
    repository.save_game(_schema(_achievement("a")), STORE_ITEM)
    session.expire_all()
    statements.clear()

    full_release = replace(
        STORE_ITEM,
        release_date=datetime(2021, 3, 1, tzinfo=UTC),
        original_release_date=datetime(2020, 9, 1, tzinfo=UTC),
        is_early_access=False,
        header_url=HEADER_URL.replace("a1", "b2"),
        texts={**STORE_ITEM.texts, Language.GERMAN: GameText("Kreuzritter-Könige III", "Fortsetzung")},
    )
    repository.save_store_item(full_release)

    writes = [" ".join(s.split()) for s in statements if s.lstrip().upper().startswith(("UPDATE", "INSERT", "DELETE"))]
    # The game row and the German translation; English is unchanged, nothing about achievements
    assert len(writes) == 2
    assert any(w.startswith("UPDATE game SET") for w in writes)
    assert any(w.startswith("UPDATE game_translation SET") for w in writes)
    game = session.get_one(Game, APP_ID)
    assert (game.release_date, game.original_release_date, game.is_early_access, game.header_url) == (
        datetime(2021, 3, 1, tzinfo=UTC),
        datetime(2020, 9, 1, tzinfo=UTC),
        False,
        HEADER_URL.replace("a1", "b2"),
    )
    assert {t.language: (t.name, t.short_description) for t in game.translations}[Language.GERMAN] == (
        "Kreuzritter-Könige III",
        "Fortsetzung",
    )


def _dlc_dates(session: Session) -> dict[int, Optional[datetime]]:
    session.expire_all()
    return {row.set_id: row.dlc_release_date for row in session.execute(select(AchievementSet.set_id, AchievementSet.dlc_release_date))}


def test_dlc_release_dates_are_saved_and_a_missing_one_keeps_the_stored(session: Session):
    repository = GameRepository(session)
    sets = (BASE_SET, make_set_schema(1, dlc_app_id=11), make_set_schema(2, dlc_app_id=12))
    first, later = datetime(2021, 3, 16, tzinfo=UTC), datetime(2022, 2, 8, tzinfo=UTC)

    repository.save_game(_schema(sets=sets), replace(STORE_ITEM, dlc_release_dates={11: first}))
    assert _dlc_dates(session) == {0: None, 1: first, 2: None}

    # The way of an import with an unchanged schema
    repository.save_store_item(replace(STORE_ITEM, dlc_release_dates={12: later}))
    assert _dlc_dates(session) == {0: None, 1: first, 2: later}


def test_save_store_item_of_unknown_game_raises(session: Session):
    with pytest.raises(GameNotFoundError):
        GameRepository(session).save_store_item(STORE_ITEM)


def test_schema_and_store_item_of_different_apps_raise(session: Session):
    with pytest.raises(ValueError, match="do not match"):
        GameRepository(session).save_game(_schema(_achievement("a")), replace(STORE_ITEM, app_id=440))
