"""AccountRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.account_dto import AccountProfile, AchievementUnlock, OwnedGameState
from achievements_analyser.database.account_repository import AccountRepository
from achievements_analyser.database.models import Game, OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.game_enums import AchievementsStatus, Platform
from achievements_analyser.stores import AccountNotInDatabaseError
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

STEAM_ID = "76561198000000003"
LAST_LOGOFF = datetime(2026, 11, 22, 2, 40, 7, tzinfo=UTC)
AVATAR_URL = "https://avatars.fastly.steamstatic.com/37d35649cffec21d6e095e33406eda19c16ad75f_full.jpg"
PROFILE = AccountProfile(STEAM_ID, "Dave6767", is_public=True, last_logoff=LAST_LOGOFF, avatar_url=AVATAR_URL)
APP_ID = 620
UNLOCKED_AT = datetime(2017, 6, 24, 16, 11, 21, tzinfo=UTC)


def _add_game(session: Session, app_id: int = APP_ID, api_names: tuple[str, ...] = ("ACH_A", "ACH_B")) -> None:
    session.add(make_game(app_id, sets=[make_set(achievements=[make_achievement(name) for name in api_names])]))
    session.flush()


@pytest.fixture
def statements(session: Session) -> Iterator[list[str]]:
    sent: list[str] = []
    connection = session.connection()

    def _record(_conn, _cursor, statement, _parameters, _context, _executemany) -> None:
        sent.append(" ".join(statement.split()))

    event.listen(connection, "before_cursor_execute", _record)
    yield sent
    event.remove(connection, "before_cursor_execute", _record)


def _writes(statements: list[str]) -> list[str]:
    return [s for s in statements if s.upper().startswith(("UPDATE", "INSERT", "DELETE"))]


def test_new_account_is_created_and_found(session: Session):
    repository = AccountRepository(session)
    assert repository.find_account(Platform.STEAM, STEAM_ID) is None

    account_id = repository.save_account(Platform.STEAM, PROFILE, "Dave")

    assert repository.find_account(Platform.STEAM, STEAM_ID) == account_id
    assert repository.get_external_id(account_id) == STEAM_ID
    account = session.get_one(PlayerAccount, account_id)
    assert (account.name, account.display_name, account.is_public, account.last_logoff, account.avatar_url) == (
        "Dave", "Dave6767", True, LAST_LOGOFF, AVATAR_URL
    )
    assert account.last_fetched_at == session.scalar(select(func.now()))


def test_new_account_without_name_raises(session: Session):
    with pytest.raises(ValueError, match="needs a name"):
        AccountRepository(session).save_account(Platform.STEAM, PROFILE, None)


def test_update_keeps_name_and_changes_display_name(session: Session, statements: list[str]):
    repository = AccountRepository(session)
    account_id = repository.save_account(Platform.STEAM, PROFILE, "Dave")
    session.expire_all()
    statements.clear()

    later = AccountProfile(STEAM_ID, "Dave7070", is_public=False, last_logoff=None, avatar_url=None)
    assert repository.save_account(Platform.STEAM, later, None) == account_id

    assert not [s for s in statements if s.upper().startswith("DELETE")]
    account = session.get_one(PlayerAccount, account_id)
    assert (account.name, account.display_name, account.is_public, account.last_logoff, account.avatar_url) == (
        "Dave", "Dave7070", False, None, None
    )


def test_same_external_id_on_one_platform_is_unique(session: Session):
    AccountRepository(session).save_account(Platform.STEAM, PROFILE, "Dave")

    session.add(PlayerAccount(platform=Platform.STEAM, external_id=STEAM_ID, name="x", display_name="x", is_public=True))
    with pytest.raises(IntegrityError):
        session.flush()


def test_unknown_account_id_raises(session: Session):
    with pytest.raises(AccountNotInDatabaseError):
        AccountRepository(session).get_external_id(999)


def test_game_ages_and_achievement_names(session: Session):
    _add_game(session)
    repository = AccountRepository(session)

    assert set(repository.game_ages([APP_ID, 440])) == {APP_ID}
    assert repository.achievement_names(APP_ID) == frozenset({"ACH_A", "ACH_B"})
    assert repository.achievement_names(440) is None


def test_owned_game_and_unlocks(session: Session, statements: list[str]):
    _add_game(session)
    repository = AccountRepository(session)
    account_id = repository.save_account(Platform.STEAM, PROFILE, "Dave")

    repository.save_owned_game(account_id, APP_ID, 100)
    assert repository.get_owned_game(account_id, APP_ID) == OwnedGameState(100, None, AchievementsStatus.PENDING, None)

    repository.save_unlocks(account_id, APP_ID, [AchievementUnlock("ACH_A", UNLOCKED_AT)], 100)
    now = session.scalar(select(func.now()))
    assert repository.get_owned_games(account_id) == {APP_ID: OwnedGameState(100, 100, AchievementsStatus.FETCHED, now)}

    # Later: one more unlock, the known one unchanged; nothing is deleted
    session.expire_all()
    statements.clear()
    repository.save_owned_game(account_id, APP_ID, 150)
    repository.save_unlocks(
        account_id, APP_ID, [AchievementUnlock("ACH_A", UNLOCKED_AT), AchievementUnlock("ACH_B", None)], 150
    )

    writes = _writes(statements)
    assert not [w for w in writes if w.upper().startswith("DELETE")]
    assert len([w for w in writes if w.startswith("INSERT INTO unlocked_achievement")]) == 1
    unlocked = session.scalars(select(UnlockedAchievement).order_by(UnlockedAchievement.api_name)).all()
    assert [(u.api_name, u.unlocked_at) for u in unlocked] == [("ACH_A", UNLOCKED_AT), ("ACH_B", None)]


def test_unlock_time_is_never_replaced_by_none(session: Session):
    _add_game(session)
    repository = AccountRepository(session)
    account_id = repository.save_account(Platform.STEAM, PROFILE, "Dave")
    repository.save_owned_game(account_id, APP_ID, 100)
    repository.save_unlocks(account_id, APP_ID, [AchievementUnlock("ACH_A", UNLOCKED_AT), AchievementUnlock("ACH_B", None)], 100)
    later = UNLOCKED_AT + timedelta(days=1)

    repository.save_unlocks(account_id, APP_ID, [AchievementUnlock("ACH_A", None), AchievementUnlock("ACH_B", later)], 100)

    unlocked = session.scalars(select(UnlockedAchievement).order_by(UnlockedAchievement.api_name)).all()
    assert [(u.api_name, u.unlocked_at) for u in unlocked] == [("ACH_A", UNLOCKED_AT), ("ACH_B", later)]


def test_achievements_status_keeps_the_unlocks_of_an_earlier_fetch(session: Session):
    _add_game(session)
    repository = AccountRepository(session)
    account_id = repository.save_account(Platform.STEAM, PROFILE, "Dave")
    repository.save_owned_game(account_id, APP_ID, 100)
    repository.save_unlocks(account_id, APP_ID, [AchievementUnlock("ACH_A", UNLOCKED_AT)], 100)
    fetched_at = session.scalar(select(func.now()))

    repository.save_owned_game(account_id, APP_ID, 150)
    repository.save_achievements_status(account_id, APP_ID, AchievementsStatus.HIDDEN)

    assert repository.get_owned_game(account_id, APP_ID) == OwnedGameState(150, 100, AchievementsStatus.HIDDEN, fetched_at)
    assert session.scalars(select(UnlockedAchievement.api_name)).all() == ["ACH_A"]


def test_writing_the_same_link_twice_is_an_upsert(session: Session):
    """A repeated link_game, or two overlapping ones, must not fail on rows that already exist."""
    _add_game(session)
    repository = AccountRepository(session)
    account_id = repository.save_account(Platform.STEAM, PROFILE, "Dave")
    unlocks = [AchievementUnlock("ACH_A", UNLOCKED_AT), AchievementUnlock("ACH_B", None)]

    for playtime in (100, 100, 120):
        repository.save_owned_game(account_id, APP_ID, playtime)
        repository.save_unlocks(account_id, APP_ID, unlocks, playtime)

    now = session.scalar(select(func.now()))
    assert repository.get_owned_game(account_id, APP_ID) == OwnedGameState(120, 120, AchievementsStatus.FETCHED, now)
    unlocked = session.scalars(select(UnlockedAchievement).order_by(UnlockedAchievement.api_name)).all()
    assert [(u.api_name, u.unlocked_at) for u in unlocked] == [("ACH_A", UNLOCKED_AT), ("ACH_B", None)]


def test_unlocks_and_status_need_the_owned_game(session: Session):
    _add_game(session)
    repository = AccountRepository(session)
    account_id = repository.save_account(Platform.STEAM, PROFILE, "Dave")

    with pytest.raises(LookupError, match="does not own game"):
        repository.save_unlocks(account_id, APP_ID, [], 100)
    with pytest.raises(LookupError, match="does not own game"):
        repository.save_achievements_status(account_id, APP_ID, AchievementsStatus.HIDDEN)


def test_achievements_status_fetched_only_comes_with_unlocks(session: Session):
    with pytest.raises(ValueError, match="save_unlocks"):
        AccountRepository(session).save_achievements_status(1, APP_ID, AchievementsStatus.FETCHED)


def test_unlock_of_unknown_achievement_is_rejected_by_the_database(session: Session):
    _add_game(session)
    repository = AccountRepository(session)
    account_id = repository.save_account(Platform.STEAM, PROFILE, "Dave")
    repository.save_owned_game(account_id, APP_ID, 100)

    with pytest.raises(IntegrityError):
        repository.save_unlocks(account_id, APP_ID, [AchievementUnlock("ACH_UNKNOWN", None)], 100)


def test_game_with_owners_cannot_be_deleted(session: Session):
    """RESTRICT: what players own and unlocked must not disappear with a game."""
    _add_game(session)
    repository = AccountRepository(session)
    account_id = repository.save_account(Platform.STEAM, PROFILE, "Dave")
    repository.save_owned_game(account_id, APP_ID, 100)

    with pytest.raises(IntegrityError):
        session.execute(text("DELETE FROM game WHERE app_id = :app_id"), {"app_id": APP_ID})


def test_deleting_an_account_removes_its_games_and_unlocks(session: Session):
    _add_game(session)
    repository = AccountRepository(session)
    account_id = repository.save_account(Platform.STEAM, PROFILE, "Dave")
    repository.save_owned_game(account_id, APP_ID, 100)
    repository.save_unlocks(account_id, APP_ID, [AchievementUnlock("ACH_A", None)], 100)

    session.execute(text("DELETE FROM player_account WHERE id = :id"), {"id": account_id})

    assert session.scalar(select(func.count()).select_from(OwnedGame)) == 0
    assert session.scalar(select(func.count()).select_from(UnlockedAchievement)) == 0
    assert session.get(Game, APP_ID) is not None


def test_game_ages_are_last_fetched_at(session: Session):
    _add_game(session)

    age = AccountRepository(session).game_ages([APP_ID])[APP_ID]

    assert abs(age - datetime.now(UTC)) < timedelta(minutes=5)
