"""Read-only: what groups of accounts have reached together, for the web layer (docs/conventions.md §4: reading without
logic).

The caller names the accounts that count (Group.counted_accounts); nothing here checks whether they are public.
"""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from typing import Any, Final, Optional

from sqlalchemy import CTE, Float, Integer, Subquery, and_, cast, column, func, or_, select, values
from sqlalchemy.orm import InstrumentedAttribute, Session

from achievements_analyser.api_dto.account_stats_dto import UnlockedAchievementName
from achievements_analyser.api_dto.group_dto import (
    Group,
    GroupFigures,
    GroupGame,
    GroupGameMember,
    GroupLastUnlock,
    GroupOverview,
    GroupRarestUnlock,
)
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import OwnedGame, UnlockedAchievement
from achievements_analyser.database.models.game_models import Achievement, Game
from achievements_analyser.database.queries.translated_names import achievement_name, game_name


class GroupStatsRepository:
    NOT_TOGETHER: Final = GroupFigures(games=None, completion=None, achievements=None, perfect_games=None, not_counted_games=None)
    NO_GAMES: Final = GroupFigures.of_figures(
        games=0,
        owned_by_all=0,
        complemented=0,
        average_completion=None,
        started_games=0,
        average_completion_all=None,
        unlocked=0,
        achievements=0,
        perfect_games=0,
        only_together=0,
        not_counted_games=0,
    )

    def __init__(self, session: Session) -> None:
        self._session = session

    def overview(self, account_ids: Collection[int], language: Language) -> GroupOverview:
        """Every field is None for fewer than two accounts."""
        [figures] = self.figures([account_ids])
        return GroupOverview.of(figures, *self._notable_unlocks(account_ids, language))

    def figures(self, groups: Sequence[Collection[int]]) -> list[GroupFigures]:
        """Of several groups at once, each given as its accounts, in the same order. NOT_TOGETHER for fewer than two accounts."""
        # `key`: the position of the group, to tell the rows of the groups apart
        counted = {key: account_ids for key, account_ids in enumerate(groups) if len(account_ids) >= Group.MIN_TOGETHER}
        if not counted:
            return [self.NOT_TOGETHER] * len(groups)
        owned = self._owned(counted)
        games = self._games(owned)
        unlocks = self._unlocks(owned)
        together = (
            select(unlocks.c.key, unlocks.c.app_id, func.count(unlocks.c.api_name.distinct()).label("unlocked"))
            .group_by(unlocks.c.key, unlocks.c.app_id)
            .subquery("together")
        )
        alone = (
            select(unlocks.c.key, unlocks.c.app_id, func.count().label("unlocked"))
            .group_by(unlocks.c.key, unlocks.c.app_id, unlocks.c.account_id)
            .subquery("alone")
        )
        best = (
            select(alone.c.key, alone.c.app_id, func.max(alone.c.unlocked).label("unlocked"))
            .group_by(alone.c.key, alone.c.app_id)
            .subquery("best")
        )
        # Without any unlock a game is in neither subquery
        per_game = (
            select(
                games,
                func.coalesce(together.c.unlocked, 0).label("together"),
                func.coalesce(best.c.unlocked, 0).label("best"),
            )
            .outerjoin(together, and_(together.c.key == games.c.key, together.c.app_id == games.c.app_id))
            .outerjoin(best, and_(best.c.key == games.c.key, best.c.app_id == games.c.app_id))
            .subquery("per_game")
        )
        known = per_game.c.known_owners > 0
        started = per_game.c.together > 0
        # A float numerator: integer division would round every share down to 0
        completion = cast(per_game.c.together, Float) * 100 / per_game.c.achievements
        perfect = per_game.c.together == per_game.c.achievements
        rows = self._session.execute(
            select(
                per_game.c.key,
                func.count().label("games"),
                func.count().filter(per_game.c.owners == per_game.c.accounts).label("owned_by_all"),
                func.count().filter(per_game.c.together > per_game.c.best).label("complemented"),
                func.avg(completion).filter(started).label("average_completion"),
                func.count().filter(started).label("started_games"),
                func.avg(completion).filter(known).label("average_completion_all"),
                # sum() of a count is numeric in PostgreSQL, which would arrive as Decimal
                cast(func.sum(per_game.c.together), Integer).label("unlocked"),
                cast(func.coalesce(func.sum(per_game.c.achievements).filter(known), 0), Integer).label("achievements"),
                func.count().filter(perfect).label("perfect_games"),
                func.count().filter(perfect, per_game.c.best < per_game.c.achievements).label("only_together"),
                func.count().filter(~known).label("not_counted_games"),
            ).group_by(per_game.c.key)
        ).all()
        found: dict[int, GroupFigures] = {}
        for row in rows:
            figures = row._asdict()
            key = figures.pop("key")
            found[key] = GroupFigures.of_figures(**figures)
        return [found.get(key, self.NO_GAMES) if key in counted else self.NOT_TOGETHER for key in range(len(groups))]

    def games(self, account_ids: Collection[int], language: Language) -> list[GroupGame]:
        """Every group game, by app id. Empty for fewer than two accounts."""
        if len(account_ids) < Group.MIN_TOGETHER:
            return []
        owned = self._owned({0: account_ids})
        games = self._games(owned)
        unlocks = self._unlocks(owned)
        together = (
            select(unlocks.c.app_id, func.count(unlocks.c.api_name.distinct()).label("unlocked"))
            .group_by(unlocks.c.app_id)
            .subquery("together")
        )
        rows = self._session.execute(
            select(
                Game.app_id,
                game_name(Game.app_id.expression, language),
                game_name(Game.app_id.expression, Language.ENGLISH),
                Game.header_url,
                games.c.achievements,
                games.c.known_owners > 0,
                func.coalesce(together.c.unlocked, 0),
            )
            .join(games, games.c.app_id == Game.app_id)
            .outerjoin(together, together.c.app_id == Game.app_id)
            .order_by(Game.app_id)
        ).all()
        members = self._members(owned, unlocks)
        return [
            GroupGame(app_id, name, name_english, header_url, achievements, unlocked if known else None, members[app_id])
            for app_id, name, name_english, header_url, achievements, known, unlocked in rows
        ]

    def _notable_unlocks(
        self, account_ids: Collection[int], language: Language
    ) -> tuple[Optional[GroupRarestUnlock], Optional[GroupLastUnlock]]:
        """The rarest and the latest unlock in the group games."""
        if len(account_ids) < Group.MIN_TOGETHER:
            return None, None
        owned = self._owned({0: account_ids})
        shared = select(owned.c.app_id).group_by(owned.c.app_id).having(func.count() >= Group.MIN_TOGETHER)
        every = self._unlocks(owned, Achievement.icon_url, Achievement.global_percent, UnlockedAchievement.unlocked_at)
        unlocks = select(every).where(every.c.app_id.in_(shared)).cte("shared_unlocks")
        lowest = select(func.min(unlocks.c.global_percent)).scalar_subquery()
        latest_at = select(func.max(unlocks.c.unlocked_at)).scalar_subquery()
        rows = self._session.execute(
            select(
                unlocks,
                achievement_name(unlocks.c.app_id, unlocks.c.api_name, language).label("name"),
                game_name(unlocks.c.app_id, language).label("game_name"),
            )
            .where(or_(unlocks.c.global_percent == lowest, unlocks.c.unlocked_at == latest_at))
            .order_by(unlocks.c.global_percent, unlocks.c.app_id, unlocks.c.api_name, unlocks.c.account_id)
        ).all()
        if not rows:
            return None, None

        def named(row: Any) -> UnlockedAchievementName:
            return UnlockedAchievementName(row.app_id, row.api_name, row.name, row.game_name, row.icon_url)

        rarest = [row for row in rows if row.global_percent == rows[0].global_percent]
        achievements = {(row.app_id, row.api_name) for row in rarest}
        rarest_unlock = GroupRarestUnlock(
            global_percent=rarest[0].global_percent,
            count=len(achievements),
            achievement=named(rarest[0]) if len(achievements) == 1 else None,
            account_ids=sorted({row.account_id for row in rarest}),
        )
        dated = [row for row in rows if row.unlocked_at is not None]
        if not dated:
            return rarest_unlock, None
        latest = max(row.unlocked_at for row in dated)
        # In the order of the rows the first is the rarest, which is the one to name (LastUnlock)
        same_time = [row for row in dated if row.unlocked_at == latest]
        return rarest_unlock, GroupLastUnlock(
            unlocked_at=latest, count=len(same_time), achievement=named(same_time[0]), account_id=same_time[0].account_id
        )

    def _members(self, owned: CTE, unlocks: CTE) -> dict[int, list[GroupGameMember]]:
        """Per game its owners among the accounts, by id, with what each of them has."""
        counts = (
            select(unlocks.c.account_id, unlocks.c.app_id, func.count().label("unlocked"))
            .group_by(unlocks.c.account_id, unlocks.c.app_id)
            .subquery("counts")
        )
        rows = self._session.execute(
            select(owned.c.app_id, owned.c.account_id, owned.c.known, func.coalesce(counts.c.unlocked, 0))
            .outerjoin(counts, and_(counts.c.account_id == owned.c.account_id, counts.c.app_id == owned.c.app_id))
            .order_by(owned.c.account_id)
        ).all()
        members: defaultdict[int, list[GroupGameMember]] = defaultdict(list)
        for app_id, account_id, known, unlocked in rows:
            members[app_id].append(GroupGameMember(account_id, unlocked if known else None))
        return members

    @staticmethod
    def _owned(groups: Mapping[int, Collection[int]]) -> CTE:
        """Every game of every account, once per group it is in: whether its unlocks are known, and the size of the group."""
        members = values(
            column("key", Integer), column("account_id", Integer), column("accounts", Integer), name="members"
        ).data([(key, account_id, len(account_ids)) for key, account_ids in groups.items() for account_id in account_ids])
        return (
            select(
                members.c.key,
                members.c.accounts,
                OwnedGame.account_id,
                OwnedGame.app_id,
                OwnedGame.achievements_fetched_at.is_not(None).label("known"),
            )
            .join(OwnedGame, OwnedGame.account_id == members.c.account_id)
            .cte("owned")
        )

    @staticmethod
    def _games(owned: CTE) -> Subquery:
        """The group games: how many own them, of how many of those the unlocks are known, and their achievements."""
        achievements = (
            select(Achievement.app_id, func.count().label("achievements"))
            .where(Achievement.archived.is_(False))
            .group_by(Achievement.app_id)
            .subquery("achievements")
        )
        shared = (
            select(
                owned.c.key,
                owned.c.accounts,
                owned.c.app_id,
                func.count().label("owners"),
                func.count().filter(owned.c.known).label("known_owners"),
            )
            .group_by(owned.c.key, owned.c.accounts, owned.c.app_id)
            .having(func.count() >= Group.MIN_TOGETHER)
            .subquery("shared")
        )
        # The join leaves out games without achievements
        return select(shared, achievements.c.achievements).join(achievements, achievements.c.app_id == shared.c.app_id).subquery("games")

    @staticmethod
    def _unlocks(owned: CTE, *more: InstrumentedAttribute[Any]) -> CTE:
        """Every counted unlock of the accounts (docs/conventions.md §12), also in games only one of them owns. `more`:
        further columns."""
        return (
            select(owned.c.key, owned.c.account_id, owned.c.app_id, UnlockedAchievement.api_name, *more)
            .join(
                UnlockedAchievement,
                and_(UnlockedAchievement.account_id == owned.c.account_id, UnlockedAchievement.app_id == owned.c.app_id),
            )
            .join(
                Achievement, and_(Achievement.app_id == UnlockedAchievement.app_id, Achievement.api_name == UnlockedAchievement.api_name)
            )
            .where(owned.c.known, Achievement.archived.is_(False))
            .cte("unlocks")
        )
