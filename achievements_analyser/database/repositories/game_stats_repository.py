"""Read-only data of the games for the web layer (CONVENTIONS.md §4: reading without logic): their names, and one game
for its page.

Everything of a game comes at once, without pages: even a game with 5000 achievements stays small enough, and the
browser filters and sorts (CONVENTIONS.md §12, decided in PLAN.md).
- Archived achievements count nowhere, neither as achievement nor as unlock.
- Owners are public accounts only: a private profile's stored games and unlocks may be long outdated.
- Unlocks count only once fetched (CONVENTIONS.md §12).
"""

from collections import defaultdict
from collections.abc import Collection
from datetime import datetime
from typing import Optional

from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.game_stats_dto import (
    GameAchievement,
    GameAchievementFigures,
    GameAchievementSet,
    GameHead,
    GameNames,
    GameOwner,
    NamedAchievement,
    RarestAchievement,
)
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.game_models import Achievement, AchievementSet, Game
from achievements_analyser.database.queries.account_visibility import public_accounts
from achievements_analyser.database.queries.translated_names import (
    achievement_description,
    achievement_name,
    game_name,
    set_name,
)


class GameStatsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def game_exists(self, app_id: int) -> bool:
        return self._session.scalar(select(exists().where(Game.app_id == app_id))) or False

    def names(self, language: Language) -> list[GameNames]:
        """Every game with at least one not archived achievement, by app id."""
        rows = self._session.execute(
            select(Game.app_id, game_name(Game.app_id.expression, language), game_name(Game.app_id.expression, Language.ENGLISH))
            .where(exists().where(Achievement.app_id == Game.app_id, Achievement.archived.is_(False)))
            .order_by(Game.app_id)
        ).all()
        return [GameNames(*row) for row in rows]

    def head(self, app_id: int, language: Language) -> Optional[GameHead]:
        """None if there is no such game."""
        row = self._session.execute(
            select(
                Game.app_id,
                game_name(Game.app_id.expression, language),
                Game.header_url,
                Game.app_type,
                Game.release_date,
                Game.original_release_date,
                Game.is_early_access,
            ).where(Game.app_id == app_id)
        ).one_or_none()
        if row is None:
            return None
        return GameHead(*row, achievements=self._figures(app_id, language))

    def achievement_sets(self, app_id: int, language: Language) -> list[GameAchievementSet]:
        """The sets with not archived achievements, both in Steam's order; sets without any are left out.

        Sets by (display_order, set_id), achievements by display_order. Achievements stored before display_order
        existed (None) come last, by api name, until the next sync fills it in.
        """
        rows = self._session.execute(
            select(
                Achievement.set_id,
                set_name(Achievement.app_id.expression, Achievement.set_id.expression, language),
                AchievementSet.dlc_app_id,
                Achievement.api_name,
                achievement_name(Achievement.app_id.expression, Achievement.api_name.expression, language),
                achievement_description(Achievement.app_id.expression, Achievement.api_name.expression, language),
                Achievement.hidden,
                Achievement.icon_url,
                Achievement.icon_gray_url,
                Achievement.global_percent,
            )
            .join(AchievementSet, and_(AchievementSet.app_id == Achievement.app_id, AchievementSet.set_id == Achievement.set_id))
            .where(Achievement.app_id == app_id, Achievement.archived.is_(False))
            .order_by(
                AchievementSet.display_order,
                AchievementSet.set_id,
                Achievement.display_order.asc().nulls_last(),
                Achievement.api_name,
            )
        ).all()
        sets: dict[int, GameAchievementSet] = {}
        for set_id, set_label, dlc_app_id, api_name, name, description, hidden, icon_url, icon_gray_url, percent in rows:
            if set_id not in sets:
                sets[set_id] = GameAchievementSet(set_id, set_label, dlc_app_id, [])
            sets[set_id].achievements.append(GameAchievement(api_name, name, description, hidden, icon_url, icon_gray_url, percent))
        return list(sets.values())

    def owners(self, app_id: int, members: Optional[Collection[int]] = None) -> list[GameOwner]:
        """The public accounts owning the game, by name; with `members` only these of them (a group, T12)."""
        accounts = public_accounts(members)
        owners = self._session.execute(
            select(
                PlayerAccount.id,
                PlayerAccount.name,
                PlayerAccount.avatar_url,
                OwnedGame.playtime_minutes,
                OwnedGame.achievements_status,
                OwnedGame.achievements_fetched_at.is_not(None),
            )
            .join(OwnedGame, OwnedGame.account_id == PlayerAccount.id)
            .where(OwnedGame.app_id == app_id, accounts)
            .order_by(PlayerAccount.name, PlayerAccount.id)
        ).all()
        unlocks: defaultdict[int, dict[str, Optional[datetime]]] = defaultdict(dict)
        rows = self._session.execute(
            select(UnlockedAchievement.account_id, UnlockedAchievement.api_name, UnlockedAchievement.unlocked_at)
            .join(Achievement, and_(Achievement.app_id == UnlockedAchievement.app_id, Achievement.api_name == UnlockedAchievement.api_name))
            .join(PlayerAccount, PlayerAccount.id == UnlockedAchievement.account_id)
            .where(UnlockedAchievement.app_id == app_id, Achievement.archived.is_(False), accounts)
        ).all()
        for account_id, api_name, unlocked_at in rows:
            unlocks[account_id][api_name] = unlocked_at
        return [
            GameOwner(
                account_id=account_id,
                name=name,
                avatar_url=avatar_url,
                playtime_minutes=playtime,
                achievements_status=status,
                # Unlocks stored before a first successful fetch are not trusted either (CONVENTIONS.md §12)
                unlocks=unlocks.get(account_id, {}) if known else None,
            )
            for account_id, name, avatar_url, playtime, status, known in owners
        ]

    def _figures(self, app_id: int, language: Language) -> GameAchievementFigures:
        total, archived, sets, average, lowest = self._session.execute(
            select(
                func.count().filter(Achievement.archived.is_(False)),
                func.count().filter(Achievement.archived.is_(True)),
                func.count(func.distinct(Achievement.set_id)).filter(Achievement.archived.is_(False)),
                func.avg(Achievement.global_percent).filter(Achievement.archived.is_(False)),
                func.min(Achievement.global_percent).filter(Achievement.archived.is_(False)),
            ).where(Achievement.app_id == app_id)
        ).one()
        if lowest is None:
            return GameAchievementFigures(total=total, archived=archived, sets=sets, average_percent=None, rarest=None)

        # count() over () is computed before LIMIT: the number of all achievements sharing the lowest percentage
        api_name, name, icon_url, ties = self._session.execute(
            select(
                Achievement.api_name,
                achievement_name(Achievement.app_id.expression, Achievement.api_name.expression, language),
                Achievement.icon_url,
                func.count().over(),
            )
            .where(Achievement.app_id == app_id, Achievement.archived.is_(False), Achievement.global_percent == lowest)
            .order_by(Achievement.api_name)
            .limit(1)
        ).one()
        single = NamedAchievement(api_name, name, icon_url) if ties == 1 else None
        return GameAchievementFigures(
            total=total,
            archived=archived,
            sets=sets,
            average_percent=average,
            rarest=RarestAchievement(global_percent=lowest, count=ties, achievement=single),
        )
