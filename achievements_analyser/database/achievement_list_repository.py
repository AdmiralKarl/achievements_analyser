"""Read-only lists of single achievements (T6), for the web layer (CONVENTIONS.md §4: reading without logic).

The database filters, limits and sorts; Python only shapes the rows. Common rules:
- Only unlocks of games fetched at least once count (CONVENTIONS.md §12); the answers say how many games are left out.
- Archived achievements count nowhere, neither as open nor as unlock (as in AccountStatsRepository).
- "Started" means at least one unlock of a not archived achievement in the game.
- "Who of us has it" (the counter "k of n" and its panel) only looks at public accounts that started the game, as the
  game page does (T7).
- Order: global percentage, most common first; ties by app id and api name, so pages do not overlap.
"""

from collections import defaultdict
from collections.abc import Sequence
from typing import Any, Final, Optional

from sqlalchemy import ColumnElement, Row, Select, and_, case, exists, func, select, true, tuple_
from sqlalchemy.orm import Session, aliased

from achievements_analyser.achievement_list_dto import (
    AchievementAccount,
    ListedAchievement,
    MissedAchievement,
    MissedAchievementList,
    MissedAchievementQuery,
    MissingAccount,
    OpenAchievement,
    OpenAchievementPage,
    OpenAchievementQuery,
    SetLabel,
)
from achievements_analyser.database.models import Achievement, AchievementSet, Game, OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.translated_names import achievement_description, achievement_name, game_name, set_name
from achievements_analyser.game_enums import Language


class AchievementListRepository:
    # The beta "most of us": at least this many public accounts must have started the game (PLAN.md T6, fixed for now)
    MOST_OF_US_MIN_OWNERS: Final = 3

    def __init__(self, session: Session) -> None:
        self._session = session

    def game_exists(self, app_id: int) -> bool:
        return self._session.scalar(select(exists().where(Game.app_id == app_id))) or False

    def account_exists(self, account_id: int) -> bool:
        return self._session.scalar(select(exists().where(PlayerAccount.id == account_id))) or False

    def open_achievements(self, account_id: int, language: Language, query: OpenAchievementQuery) -> OpenAchievementPage:
        """The account's not unlocked achievements in its counted games, one page of them.

        Does not check is_public; the caller does. With per_game, a game shows only its N most common open
        achievements. Each row says how many of our public accounts started the game and how many of them have it.
        """
        games = select(OwnedGame.app_id).where(OwnedGame.account_id == account_id, OwnedGame.achievements_fetched_at.is_not(None))
        if query.started_only:
            games = games.where(self._started(OwnedGame.account_id.expression, OwnedGame.app_id.expression))
        if query.app_id is not None:
            games = games.where(OwnedGame.app_id == query.app_id)
        counted = games.subquery("counted")

        unlocked = exists().where(
            UnlockedAchievement.account_id == account_id,
            UnlockedAchievement.app_id == Achievement.app_id,
            UnlockedAchievement.api_name == Achievement.api_name,
        )
        open_ = (
            select(
                Achievement.app_id,
                Achievement.api_name,
                Achievement.global_percent,
                func.row_number()
                .over(partition_by=Achievement.app_id, order_by=(Achievement.global_percent.desc(), Achievement.api_name))
                .label("rank_in_game"),
            )
            .join(counted, counted.c.app_id == Achievement.app_id)
            .where(Achievement.archived.is_(False), ~unlocked)
            .subquery("open")
        )
        capped = select(open_).where(true() if query.per_game is None else open_.c.rank_in_game <= query.per_game).subquery("capped")

        total = self._session.scalar(select(func.count()).select_from(capped)) or 0
        page = (
            select(capped)
            .order_by(capped.c.global_percent.desc(), capped.c.app_id, capped.c.api_name)
            .limit(query.page_size)
            .offset((query.page - 1) * query.page_size)
            .subquery("page")
        )
        rows = self._session.execute(
            self._achievement_columns(page.c.app_id, page.c.api_name, language)
            .join(page, and_(page.c.app_id == Achievement.app_id, page.c.api_name == Achievement.api_name))
            .order_by(page.c.global_percent.desc(), page.c.app_id, page.c.api_name)
        ).all()
        counts = self._who_counts([(row.app_id, row.api_name) for row in rows])
        return OpenAchievementPage(
            items=[OpenAchievement(self._listed(row), *counts.get((row.app_id, row.api_name), (0, 0))) for row in rows],
            total=total,
            page=query.page,
            page_size=query.page_size,
            not_counted_games=self._not_counted_games(OwnedGame.account_id == account_id),
        )

    def missed_achievements(self, language: Language, query: MissedAchievementQuery) -> MissedAchievementList:
        """Achievements many players have, but some of our players lack in a game they started: a top list.

        - One row per achievement with every public account that started the game and lacks it.
        - most_of_us (beta): only if at least MOST_OF_US_MIN_OWNERS public accounts started the game and more than
          half of them have it.
        - player: only achievements this account lacks; the row still lists all others who lack it too.
        - Limits, in this order:
          1. per_game: a game keeps its N most common rows.
          2. per_player: of what is left, an account keeps its N most common rows in which it is the only one
             lacking the achievement. Rows with several accounts do not count here: one row must not use up the
             allowance of many players.
          Applying per_game first means a player's allowance is not spent on rows that per_game drops anyway.
        - limit: the top rows after both limits; has_more says whether there are more.
        """
        started = (
            select(OwnedGame.account_id, OwnedGame.app_id)
            .join(PlayerAccount, PlayerAccount.id == OwnedGame.account_id)
            .where(
                PlayerAccount.is_public.is_(True),
                OwnedGame.achievements_fetched_at.is_not(None),
                self._started(OwnedGame.account_id.expression, OwnedGame.app_id.expression),
            )
            .cte("started")
        )
        owners = select(started.c.app_id, func.count().label("owners")).group_by(started.c.app_id).subquery("owners")
        unlocked = exists().where(
            UnlockedAchievement.account_id == started.c.account_id,
            UnlockedAchievement.app_id == Achievement.app_id,
            UnlockedAchievement.api_name == Achievement.api_name,
        )
        lacking = (
            select(started.c.account_id, Achievement.app_id, Achievement.api_name)
            .join(started, started.c.app_id == Achievement.app_id)
            .where(Achievement.archived.is_(False), ~unlocked)
            .subquery("lacking")
        )
        missing_count = func.count().label("missing_count")
        per_achievement = select(
            lacking.c.app_id,
            lacking.c.api_name,
            missing_count,
            # The only account lacking it, for per_player; NULL for rows with several
            case((func.count() == 1, func.min(lacking.c.account_id))).label("single_account"),
        ).group_by(lacking.c.app_id, lacking.c.api_name)
        if query.player is not None:
            per_achievement = per_achievement.having(func.bool_or(lacking.c.account_id == query.player))
        grouped = per_achievement.subquery("grouped")

        filtered = (
            select(grouped, Achievement.global_percent, owners.c.owners)
            .join(Achievement, and_(Achievement.app_id == grouped.c.app_id, Achievement.api_name == grouped.c.api_name))
            .join(AchievementSet, and_(AchievementSet.app_id == Achievement.app_id, AchievementSet.set_id == Achievement.set_id))
            .join(owners, owners.c.app_id == grouped.c.app_id)
        )
        if query.most_of_us:
            have = owners.c.owners - grouped.c.missing_count
            filtered = filtered.where(owners.c.owners >= self.MOST_OF_US_MIN_OWNERS, have * 2 > owners.c.owners)
        if query.hide_dlc:
            filtered = filtered.where(AchievementSet.dlc_app_id.is_(None))
        if query.app_id is not None:
            filtered = filtered.where(grouped.c.app_id == query.app_id)
        candidates = filtered.subquery("candidates")

        order = (candidates.c.global_percent.desc(), candidates.c.app_id, candidates.c.api_name)
        by_game = select(
            candidates,
            func.row_number().over(partition_by=candidates.c.app_id, order_by=order).label("game_rank"),
        ).subquery("by_game")
        game_capped = select(by_game).where(true() if query.per_game is None else by_game.c.game_rank <= query.per_game).subquery("game_capped")
        player_order = (game_capped.c.global_percent.desc(), game_capped.c.app_id, game_capped.c.api_name)
        by_player = select(
            game_capped,
            # Rows with several accounts share the partition NULL; their rank is never looked at
            func.row_number().over(partition_by=game_capped.c.single_account, order_by=player_order).label("player_rank"),
        ).subquery("by_player")
        kept = select(by_player.c.app_id, by_player.c.api_name, by_player.c.global_percent, by_player.c.owners)
        if query.per_player is not None:
            kept = kept.where((by_player.c.single_account.is_(None)) | (by_player.c.player_rank <= query.per_player))
        top = (
            kept.order_by(by_player.c.global_percent.desc(), by_player.c.app_id, by_player.c.api_name)
            # One more than asked for tells whether there are more
            .limit(query.limit + 1)
            .subquery("top")
        )
        rows = self._session.execute(
            self._achievement_columns(top.c.app_id, top.c.api_name, language)
            .add_columns(top.c.owners)
            .join(top, and_(top.c.app_id == Achievement.app_id, top.c.api_name == Achievement.api_name))
            .order_by(top.c.global_percent.desc(), top.c.app_id, top.c.api_name)
        ).all()
        rows, has_more = rows[: query.limit], len(rows) > query.limit
        missing = self._missing_accounts([(row.app_id, row.api_name) for row in rows])
        return MissedAchievementList(
            items=[MissedAchievement(self._listed(row), missing[row.app_id, row.api_name], row.owners) for row in rows],
            has_more=has_more,
            not_counted_games=self._not_counted_games(PlayerAccount.is_public.is_(True)),
        )

    def achievement_accounts(self, app_id: int, api_name: str) -> Optional[list[AchievementAccount]]:
        """Who of us has one achievement and who lacks it: the public accounts that started its game, by name.

        None if there is no such achievement, or if it is archived (it counts nowhere).
        """
        archived = self._session.scalar(select(Achievement.archived).where(Achievement.app_id == app_id, Achievement.api_name == api_name))
        if archived is None or archived:
            return None
        # An alias: the condition "started" looks at the unlocks of the game itself
        unlock = aliased(UnlockedAchievement)
        rows = self._session.execute(
            select(
                PlayerAccount.id,
                PlayerAccount.name,
                PlayerAccount.avatar_url,
                OwnedGame.playtime_minutes,
                unlock.account_id.is_not(None),
                unlock.unlocked_at,
            )
            .select_from(OwnedGame)
            .join(PlayerAccount, PlayerAccount.id == OwnedGame.account_id)
            .outerjoin(unlock, and_(unlock.account_id == OwnedGame.account_id, unlock.app_id == OwnedGame.app_id, unlock.api_name == api_name))
            .where(
                OwnedGame.app_id == app_id,
                PlayerAccount.is_public.is_(True),
                OwnedGame.achievements_fetched_at.is_not(None),
                self._started(OwnedGame.account_id.expression, OwnedGame.app_id.expression),
            )
            .order_by(PlayerAccount.name, PlayerAccount.id)
        ).all()
        return [AchievementAccount(*row) for row in rows]

    def _who_counts(self, achievements: Sequence[tuple[int, str]]) -> dict[tuple[int, str], tuple[int, int]]:
        """Per achievement: the public accounts that started its game, and how many of them have it.

        An achievement whose game nobody started is missing from the result.
        """
        if not achievements:
            return {}
        started = (
            select(OwnedGame.account_id, OwnedGame.app_id)
            .join(PlayerAccount, PlayerAccount.id == OwnedGame.account_id)
            .where(
                OwnedGame.app_id.in_({app_id for app_id, _ in achievements}),
                PlayerAccount.is_public.is_(True),
                OwnedGame.achievements_fetched_at.is_not(None),
                self._started(OwnedGame.account_id.expression, OwnedGame.app_id.expression),
            )
            .subquery("started")
        )
        rows = self._session.execute(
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

    def _missing_accounts(self, achievements: Sequence[tuple[int, str]]) -> dict[tuple[int, str], list[MissingAccount]]:
        """Per achievement: the public accounts that started its game and lack it, most playtime first."""
        result: defaultdict[tuple[int, str], list[MissingAccount]] = defaultdict(list)
        if not achievements:
            return result
        unlocked = exists().where(
            UnlockedAchievement.account_id == OwnedGame.account_id,
            UnlockedAchievement.app_id == Achievement.app_id,
            UnlockedAchievement.api_name == Achievement.api_name,
        )
        rows = self._session.execute(
            select(
                Achievement.app_id,
                Achievement.api_name,
                PlayerAccount.id,
                PlayerAccount.name,
                PlayerAccount.avatar_url,
                OwnedGame.playtime_minutes,
            )
            .join(OwnedGame, OwnedGame.app_id == Achievement.app_id)
            .join(PlayerAccount, PlayerAccount.id == OwnedGame.account_id)
            .where(
                tuple_(Achievement.app_id, Achievement.api_name).in_(achievements),
                PlayerAccount.is_public.is_(True),
                OwnedGame.achievements_fetched_at.is_not(None),
                self._started(OwnedGame.account_id.expression, OwnedGame.app_id.expression),
                ~unlocked,
            )
            .order_by(OwnedGame.playtime_minutes.desc(), PlayerAccount.name, PlayerAccount.id)
        ).all()
        for app_id, api_name, account_id, name, avatar_url, playtime in rows:
            result[app_id, api_name].append(MissingAccount(account_id, name, avatar_url, playtime))
        return result

    def _not_counted_games(self, accounts: ColumnElement[bool]) -> int:
        """Owned games with achievements whose unlocks were never fetched, of the accounts matching `accounts`."""
        has_achievements = exists().where(Achievement.app_id == OwnedGame.app_id, Achievement.archived.is_(False))
        return (
            self._session.scalar(
                select(func.count())
                .select_from(OwnedGame)
                .join(PlayerAccount, PlayerAccount.id == OwnedGame.account_id)
                .where(accounts, OwnedGame.achievements_fetched_at.is_(None), has_achievements)
            )
            or 0
        )

    @staticmethod
    def _started(account_id: ColumnElement[Any], app_id: ColumnElement[Any]) -> ColumnElement[bool]:
        """The account has at least one unlock of a not archived achievement in the game."""
        return exists().where(
            UnlockedAchievement.account_id == account_id,
            UnlockedAchievement.app_id == app_id,
            Achievement.app_id == UnlockedAchievement.app_id,
            Achievement.api_name == UnlockedAchievement.api_name,
            Achievement.archived.is_(False),
        ).correlate_except(UnlockedAchievement, Achievement)

    @staticmethod
    def _achievement_columns(app_id: ColumnElement[Any], api_name: ColumnElement[Any], language: Language) -> Select[*tuple[Any, ...]]:
        """Everything ListedAchievement needs, from Achievement joined with its game and set; the caller joins the rows."""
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

    @staticmethod
    def _listed(row: Row[Any]) -> ListedAchievement:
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
