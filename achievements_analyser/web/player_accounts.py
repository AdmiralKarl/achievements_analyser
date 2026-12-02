"""The tracked player accounts and their own statistics (CONVENTIONS.md §12). Every logged-in user sees them.

    GET /api/accounts
        every account with the figures of the list of players
    GET /api/accounts/<id>
        head data of a profile: names, platform id, avatar, number of games
    GET /api/accounts/<id>/stats/overview?lang=<Language value>
        the key figures of a profile and how far its unlocks are known
    GET /api/accounts/<id>/games?lang=<Language value>
        every owned game with its progress; the frontend searches, filters and sorts (CONVENTIONS.md §12)
    GET /api/accounts/<id>/stats/achievements/open?lang=&page=1&page_size=50&games=started&per_game=all&app_id=
        the account's open achievements, most common (by Steam's global percentage) first, paged by the server
        (an account can have over 10,000). games=started (default): only games with at least one unlock, games=all:
        every counted game. per_game=N (1–1000, or all): only a game's N most common. app_id: only this game
        (404 if unknown). Each row also has owners (our public accounts that started the game) and have (how many
        of them have it), for the counter "k of n". Answer: {items, total, page, page_size, not_counted_games}.
    GET /api/accounts/<id>/stats/achievements/rarest?lang=&page=1&page_size=50&per_game=all&app_id=&hide_dlc=0
        the account's unlocks, rarest first (order: AchievementListRepository._rarest_order), paged like "open".
        Each row has unlocked_at (null if Steam gave no time), owners and have. hide_dlc=1: without achievements of DLCs.
    GET /api/accounts/<id>/stats/achievements/global-percentage-distribution?games=started
        the account's achievements by Steam's global percentage, per 0.1 %: {bin_width, unlocked, open}, both lists as
        in /api/stats/achievements/global-percentage-distribution. games as for "open"; it only changes `open`.

Only games with fetched unlocks count (CONVENTIONS.md §12); `games.not_counted` says how many are left out.
A private profile has its account data, but every figure is null and its list of games is empty. An unknown id answers 404 not_found.
Percentages are 0–100. Plain reading without logic, so the views use the repository directly (CONVENTIONS.md §4).

Not to be confused with web/account.py: that one is about the logged-in web user.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final, Optional

from flask import Blueprint, Response, jsonify
from sqlalchemy.orm import Session

from achievements_analyser.account_stats_dto import AccountGame, AccountGames, AccountRarity, AccountSummary, UnlockedAchievementName
from achievements_analyser.achievement_list_dto import AccountRarestPage, AccountRarestQuery, OpenAchievementPage, OpenAchievementQuery
from achievements_analyser.database.account_stats_repository import AccountStatsRepository
from achievements_analyser.database.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.percentage_bins import BIN_WIDTH
from achievements_analyser.game_enums import AchievementsStatus
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.achievement_json import listed_achievement_json
from achievements_analyser.web.params import MAX_ID, cap_param, choice_param, flag_param, id_param, language_param, page_params
from achievements_analyser.web.security import API_PREFIX
from achievements_analyser.web.timestamps import utc_iso

# Of both lists, "open" and "rarest"
LIST_PAGE_SIZE: Final = 50
LIST_MAX_PAGE_SIZE: Final = 100
# More than any game has achievements; only there to keep the number sane
MAX_PER_GAME: Final = 1000


def player_accounts_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("player_accounts", __name__, url_prefix=f"{API_PREFIX}/accounts")

    @blueprint.get("")
    def accounts() -> Response:
        # The whole list: it grows with the accounts someone adds by hand, not with the database (CONVENTIONS.md §12)
        return jsonify([_list_entry_json(summary) for summary in AccountStatsRepository(session()).summaries()])

    @blueprint.get("/<int:account_id>")
    def account(account_id: int) -> Response:
        summary = _summary_or_404(AccountStatsRepository(session()), account_id)
        info = summary.account
        games = summary.games
        return jsonify(
            id=info.id,
            platform=info.platform.value,
            external_id=info.external_id,
            name=info.name,
            display_name=info.display_name,
            avatar_url=info.avatar_url,
            is_public=info.is_public,
            last_fetched_at=_utc_iso(info.last_fetched_at),
            games=None if games is None else {"total": games.total, "with_achievements": games.with_achievements},
        )

    @blueprint.get("/<int:account_id>/stats/overview")
    def overview(account_id: int) -> Response:
        # Parameters first: an invalid lang answers 400 before the account is looked up
        language = language_param()
        repository = AccountStatsRepository(session())
        summary = _summary_or_404(repository, account_id)
        games, progress = summary.games, summary.progress
        if games is None or progress is None:
            return jsonify(
                games=None, completion=None, achievements=None, perfect_games=None, rarest=None, average_rarity=None, last_unlock=None
            )
        rarity = repository.rarity(account_id, language)
        return jsonify(
            games=_games_json(games),
            completion={
                "average": progress.average_completion,
                "started_games": progress.started_games,
                "average_all": progress.average_completion_all,
            },
            achievements={"unlocked": progress.unlocked, "total": progress.achievements},
            perfect_games=progress.perfect_games,
            rarest=_rarest_json(rarity),
            average_rarity=None if rarity is None else rarity.average_percent,
            last_unlock=_last_unlock_json(rarity),
        )

    @blueprint.get("/<int:account_id>/games")
    def games(account_id: int) -> Response:
        language = language_param()
        repository = AccountStatsRepository(session())
        summary = _summary_or_404(repository, account_id)
        if not summary.account.is_public:
            return jsonify([])
        # The whole list: limited by the account's library (CONVENTIONS.md §12, sorting in the browser)
        return jsonify([_game_json(game) for game in repository.games(account_id, language)])

    @blueprint.get("/<int:account_id>/stats/achievements/open")
    def open_achievements(account_id: int) -> Response:
        language = language_param()
        page, page_size = page_params(LIST_PAGE_SIZE, LIST_MAX_PAGE_SIZE)
        query = OpenAchievementQuery(
            started_only=_started_only_param(),
            per_game=cap_param("per_game", None, MAX_PER_GAME),
            app_id=id_param("app_id"),
            page=page,
            page_size=page_size,
        )
        summary = _summary_or_404(AccountStatsRepository(session()), account_id)
        lists = AchievementListRepository(session())
        if query.app_id is not None and not lists.game_exists(query.app_id):
            raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "app_id"})
        if not summary.account.is_public:
            return _open_page_json(OpenAchievementPage(items=[], total=0, page=page, page_size=page_size, not_counted_games=0))
        return _open_page_json(lists.open_achievements(account_id, language, query))

    @blueprint.get("/<int:account_id>/stats/achievements/rarest")
    def rarest_achievements(account_id: int) -> Response:
        language = language_param()
        page, page_size = page_params(LIST_PAGE_SIZE, LIST_MAX_PAGE_SIZE)
        query = AccountRarestQuery(
            per_game=cap_param("per_game", None, MAX_PER_GAME),
            app_id=id_param("app_id"),
            hide_dlc=flag_param("hide_dlc"),
            page=page,
            page_size=page_size,
        )
        summary = _summary_or_404(AccountStatsRepository(session()), account_id)
        lists = AchievementListRepository(session())
        if query.app_id is not None and not lists.game_exists(query.app_id):
            raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "app_id"})
        if not summary.account.is_public:
            return _rarest_page_json(AccountRarestPage(items=[], total=0, page=page, page_size=page_size, not_counted_games=0))
        return _rarest_page_json(lists.account_rarest_achievements(account_id, language, query))

    @blueprint.get("/<int:account_id>/stats/achievements/global-percentage-distribution")
    def global_percentage_distribution(account_id: int) -> Response:
        started_only = _started_only_param()
        repository = AccountStatsRepository(session())
        summary = _summary_or_404(repository, account_id)
        if not summary.account.is_public:
            return jsonify(bin_width=BIN_WIDTH, unlocked=None, open=None)
        histogram = repository.global_percentage_distribution(account_id, started_only=started_only)
        return jsonify(bin_width=histogram.bin_width, unlocked=histogram.unlocked, open=histogram.open)

    return blueprint


def _started_only_param() -> bool:
    return choice_param("games", ("started", "all"), "started") == "started"


def _open_page_json(result: OpenAchievementPage) -> Response:
    return jsonify(
        items=[listed_achievement_json(item.achievement) | {"owners": item.owners, "have": item.have} for item in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        not_counted_games=result.not_counted_games,
    )


def _rarest_page_json(result: AccountRarestPage) -> Response:
    return jsonify(
        items=[
            listed_achievement_json(item.achievement)
            | {"unlocked_at": utc_iso(item.unlocked_at), "owners": item.owners, "have": item.have}
            for item in result.items
        ],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        not_counted_games=result.not_counted_games,
    )


def _game_json(game: AccountGame) -> dict[str, object]:
    return {
        "app_id": game.app_id,
        "name": game.name,
        "name_english": game.name_english,
        "header_url": game.header_url,
        "playtime_minutes": game.playtime_minutes,
        "achievements_status": game.achievements_status.value,
        "achievements": game.achievements,
        "unlocked": game.unlocked,
        "last_unlocked_at": None if game.last_unlocked_at is None else _utc_iso(game.last_unlocked_at),
    }


def _summary_or_404(repository: AccountStatsRepository, account_id: int) -> AccountSummary:
    # A larger id would make the query fail instead of finding nothing
    summary = repository.summary(account_id) if account_id <= MAX_ID else None
    if summary is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return summary


def _list_entry_json(summary: AccountSummary) -> dict[str, object]:
    info, games, progress = summary.account, summary.games, summary.progress
    return {
        "id": info.id,
        # The settings page searches the list by platform id too, when a user links their account
        "external_id": info.external_id,
        "name": info.name,
        "display_name": info.display_name,
        "avatar_url": info.avatar_url,
        "is_public": info.is_public,
        "last_fetched_at": _utc_iso(info.last_fetched_at),
        "games_with_achievements": None if games is None else games.with_achievements,
        "unlocked_achievements": None if progress is None else progress.unlocked,
        "average_completion": None if progress is None else progress.average_completion,
        "perfect_games": None if progress is None else progress.perfect_games,
        "not_counted_games": None if games is None else games.not_counted,
        # Games with achievements Steam does not show; equal to games_with_achievements: the player hides them all
        "hidden_games": None if games is None else games.by_status[AchievementsStatus.HIDDEN],
    }


def _games_json(games: AccountGames) -> dict[str, object]:
    return {
        "total": games.total,
        "with_achievements": games.with_achievements,
        "without_achievements": games.without_achievements,
        "by_status": {status.value: count for status, count in games.by_status.items()},
        "counted": games.counted,
        "not_counted": games.not_counted,
    }


def _last_unlock_json(rarity: Optional[AccountRarity]) -> Optional[dict[str, object]]:
    """The latest unlock; of several at the same time the rarest (LastUnlock), count says how many share it."""
    if rarity is None or rarity.last_unlock is None:
        return None
    last = rarity.last_unlock
    return {"unlocked_at": _utc_iso(last.unlocked_at), "count": last.count, "achievement": _unlocked_name_json(last.achievement)}


def _utc_iso(moment: datetime) -> str:
    """ISO 8601 in UTC (CONVENTIONS.md §12). The driver returns the time in the session's time zone, not always UTC;
    Flask's jsonify would send a datetime as an HTTP date instead."""
    return moment.astimezone(UTC).isoformat()


def _rarest_json(rarity: Optional[AccountRarity]) -> Optional[dict[str, object]]:
    if rarity is None:
        return None
    rarest = rarity.rarest
    return {
        "global_percent": rarest.global_percent,
        "count": rarest.count,
        "achievement": None if rarest.achievement is None else _unlocked_name_json(rarest.achievement),
    }


def _unlocked_name_json(achievement: UnlockedAchievementName) -> dict[str, object]:
    return {
        "app_id": achievement.app_id,
        "api_name": achievement.api_name,
        "name": achievement.name,
        "game_name": achievement.game_name,
        "icon_url": achievement.icon_url,
    }
