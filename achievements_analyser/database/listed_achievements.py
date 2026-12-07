"""What the read-only lists of achievements share: which unlocks count, who started a game, and the columns
of a row.

Used by AchievementListRepository (T6, T9), UnlockFeedRepository (T10) and AchievementSearchRepository (T13), so that
all follow the same rules (CONVENTIONS.md §12): only unlocks of games fetched at least once, no archived achievements.
"""

from collections.abc import Sequence
from typing import Any, Final

from sqlalchemy import ColumnElement, Row, Select, and_, exists, func, select, tuple_
from sqlalchemy.orm import Session

from achievements_analyser.database.models import (
    Achievement,
    AchievementSet,
    Game,
    OwnedGame,
    PlayerAccount,
    UnlockedAchievement,
)
from achievements_analyser.database.translated_names import (
    achievement_description,
    achievement_name,
    game_name,
    set_name,
)
from achievements_analyser.dto.achievement_list import ListedAchievement, SetLabel
from achievements_analyser.game_enums import Language

# Steam calls achievements below this global percentage rare; what "only rare ones" means in the lists (T10)
RARE_BELOW: Final = 10.0


def counted_unlocks(accounts: ColumnElement[bool]) -> Select[*tuple[Any, ...]]:
    """Every counted unlock of the accounts matching `accounts` (a condition on PlayerAccount), with what the lists sort
    and filter by. The caller can add conditions; unlocked_at is NULL if the platform gave no time."""
    return (
        select(
            UnlockedAchievement.account_id,
            Achievement.app_id,
            Achievement.api_name,
            Achievement.global_percent,
            Achievement.display_order,
            AchievementSet.dlc_app_id,
            UnlockedAchievement.unlocked_at,
        )
        .select_from(UnlockedAchievement)
        .join(Achievement, and_(Achievement.app_id == UnlockedAchievement.app_id, Achievement.api_name == UnlockedAchievement.api_name))
        .join(AchievementSet, and_(AchievementSet.app_id == Achievement.app_id, AchievementSet.set_id == Achievement.set_id))
        .join(OwnedGame, and_(OwnedGame.account_id == UnlockedAchievement.account_id, OwnedGame.app_id == UnlockedAchievement.app_id))
        .join(PlayerAccount, PlayerAccount.id == UnlockedAchievement.account_id)
        .where(accounts, OwnedGame.achievements_fetched_at.is_not(None), Achievement.archived.is_(False))
    )


def not_counted_games(session: Session, accounts: ColumnElement[bool]) -> int:
    """Owned games with achievements whose unlocks were never fetched, of the accounts matching `accounts`."""
    has_achievements = exists().where(Achievement.app_id == OwnedGame.app_id, Achievement.archived.is_(False))
    return (
        session.scalar(
            select(func.count())
            .select_from(OwnedGame)
            .join(PlayerAccount, PlayerAccount.id == OwnedGame.account_id)
            .where(accounts, OwnedGame.achievements_fetched_at.is_(None), has_achievements)
        )
        or 0
    )


def started_game() -> ColumnElement[bool]:
    """A condition on OwnedGame: its account has at least one unlock of a not archived achievement in the game."""
    return exists().where(
        UnlockedAchievement.account_id == OwnedGame.account_id,
        UnlockedAchievement.app_id == OwnedGame.app_id,
        Achievement.app_id == UnlockedAchievement.app_id,
        Achievement.api_name == UnlockedAchievement.api_name,
        Achievement.archived.is_(False),
    ).correlate_except(UnlockedAchievement, Achievement)


def who_counts(
    session: Session, achievements: Sequence[tuple[int, str]], accounts: ColumnElement[bool]
) -> dict[tuple[int, str], tuple[int, int]]:
    """Per achievement: how many of the accounts started its game, and how many of those have it.

    An achievement whose game nobody started is missing from the result.
    """
    if not achievements:
        return {}
    started = (
        select(OwnedGame.account_id, OwnedGame.app_id)
        .join(PlayerAccount, PlayerAccount.id == OwnedGame.account_id)
        .where(
            OwnedGame.app_id.in_({app_id for app_id, _ in achievements}),
            accounts,
            OwnedGame.achievements_fetched_at.is_not(None),
            started_game(),
        )
        .subquery("started")
    )
    rows = session.execute(
        select(Achievement.app_id, Achievement.api_name, func.count(), func.count(UnlockedAchievement.account_id))
        .join(started, started.c.app_id == Achievement.app_id)
        .outerjoin(
            UnlockedAchievement,
            and_(
                UnlockedAchievement.account_id == started.c.account_id,
                UnlockedAchievement.app_id == Achievement.app_id,
                UnlockedAchievement.api_name == Achievement.api_name,
            ),
        )
        .where(tuple_(Achievement.app_id, Achievement.api_name).in_(achievements))
        .group_by(Achievement.app_id, Achievement.api_name)
    ).all()
    return {(app_id, api_name): (owners, have) for app_id, api_name, owners, have in rows}


def listed_achievement_columns(app_id: ColumnElement[Any], api_name: ColumnElement[Any], language: Language) -> Select[*tuple[Any, ...]]:
    """Everything listed_achievement() needs, from Achievement joined with its game and set; the caller joins the rows."""
    return (
        select(
            Achievement.app_id,
            game_name(app_id, language).label("game_name"),
            Game.header_url,
            Achievement.api_name,
            achievement_name(app_id, api_name, language).label("name"),
            achievement_description(app_id, api_name, language).label("description"),
            Achievement.hidden,
            Achievement.icon_url,
            Achievement.icon_gray_url,
            Achievement.global_percent,
            Achievement.set_id,
            AchievementSet.dlc_app_id,
            set_name(app_id, Achievement.set_id.expression, language).label("set_name"),
        )
        .select_from(Achievement)
        .join(Game, Game.app_id == Achievement.app_id)
        .join(AchievementSet, and_(AchievementSet.app_id == Achievement.app_id, AchievementSet.set_id == Achievement.set_id))
    )


def listed_achievement(row: Row[Any]) -> ListedAchievement:
    """From a row with the columns of listed_achievement_columns()."""
    return ListedAchievement(
        app_id=row.app_id,
        game_name=row.game_name,
        header_url=row.header_url,
        api_name=row.api_name,
        name=row.name,
        description=row.description,
        hidden=row.hidden,
        icon_url=row.icon_url,
        icon_gray_url=row.icon_gray_url,
        global_percent=row.global_percent,
        # Set 0 is the default set without a name (see AchievementSet)
        achievement_set=None if row.set_id == 0 else SetLabel(row.set_id, row.set_name, row.dlc_app_id),
    )
