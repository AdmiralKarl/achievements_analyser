"""Read-only: what groups of accounts have reached together, for the web layer (docs/conventions.md §4: reading without
logic).

The caller names the accounts that count (Group.counted_accounts); nothing here checks whether they are public.
"""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from typing import Final

from sqlalchemy import CTE, Integer, Subquery, and_, cast, column, func, select, values
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.group_dto import GroupGame, GroupGameMember, GroupOverview
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import OwnedGame, UnlockedAchievement
from achievements_analyser.database.models.game_models import Achievement, Game
from achievements_analyser.database.queries.translated_names import game_name


class GroupStatsRepository:
    # With fewer counted members there is no "together", and a game is a group game from two owners on
    MIN_ACCOUNTS: Final = 2
    NOT_TOGETHER: Final = GroupOverview(games=None, achievements=None, perfect_games=None, not_counted_games=None)
    NO_GAMES: Final = GroupOverview.of_figures(
        games=0, owned_by_all=0, complemented=0, unlocked=0, achievements=0, perfect_games=0, only_together=0, not_counted_games=0
    )

    def __init__(self, session: Session) -> None:
        self._session = session

    def overview(self, account_ids: Collection[int]) -> GroupOverview:
        """NOT_TOGETHER for fewer than two accounts."""
        return self.overviews([account_ids])[0]

    def overviews(self, groups: Sequence[Collection[int]]) -> list[GroupOverview]:
        """The same for several groups at once, each given as its accounts, in the same order."""
        # `key`: the position of the group, to tell the rows of the groups apart
        counted = {key: account_ids for key, account_ids in enumerate(groups) if len(account_ids) >= self.MIN_ACCOUNTS}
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
        perfect = per_game.c.together == per_game.c.achievements
        rows = self._session.execute(
            select(
                per_game.c.key,
                func.count().label("games"),
                func.count().filter(per_game.c.owners == per_game.c.accounts).label("owned_by_all"),
                func.count().filter(per_game.c.together > per_game.c.best).label("complemented"),
                # sum() of a count is numeric in PostgreSQL, which would arrive as Decimal
                cast(func.sum(per_game.c.together), Integer).label("unlocked"),
                cast(func.coalesce(func.sum(per_game.c.achievements).filter(known), 0), Integer).label("achievements"),
                func.count().filter(perfect).label("perfect_games"),
                func.count().filter(perfect, per_game.c.best < per_game.c.achievements).label("only_together"),
                func.count().filter(~known).label("not_counted_games"),
            ).group_by(per_game.c.key)
        ).all()
        found: dict[int, GroupOverview] = {}
        for row in rows:
            figures = row._asdict()
            key = figures.pop("key")
            found[key] = GroupOverview.of_figures(**figures)
        return [found.get(key, self.NO_GAMES) if key in counted else self.NOT_TOGETHER for key in range(len(groups))]

    def games(self, account_ids: Collection[int], language: Language) -> list[GroupGame]:
        """Every group game, by app id. Empty for fewer than two accounts."""
        if len(account_ids) < self.MIN_ACCOUNTS:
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

    @classmethod
    def _games(cls, owned: CTE) -> Subquery:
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
            .having(func.count() >= cls.MIN_ACCOUNTS)
            .subquery("shared")
        )
        # The join leaves out games without achievements
        return select(shared, achievements.c.achievements).join(achievements, achievements.c.app_id == shared.c.app_id).subquery("games")

    @staticmethod
    def _unlocks(owned: CTE) -> CTE:
        """Every counted unlock of the accounts (docs/conventions.md §12), also in games only one of them owns."""
        return (
            select(owned.c.key, owned.c.account_id, owned.c.app_id, UnlockedAchievement.api_name)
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
