"""The JSON of the unlocks over time (T10), shared by the endpoints in web/player_accounts.py and web/stats.py."""

from collections.abc import Iterable

from flask import Response, jsonify

from achievements_analyser.unlock_feed_dto import DayCount, UnlockFeedPage, UnlockGroup
from achievements_analyser.web.achievement_json import listed_achievement_json
from achievements_analyser.web.timestamps import utc_iso


def day_counts_json(days: Iterable[DayCount]) -> list[dict[str, object]]:
    """A day is a calendar date without a time zone: "2026-12-01"."""
    return [{"day": entry.day.isoformat(), "count": entry.count} for entry in days]


def unlock_feed_json(result: UnlockFeedPage, *, with_account: bool) -> Response:
    """with_account: name the account of each group; an account's own feed leaves it out."""
    return jsonify(
        items=[_group_json(group) | (_account_json(group) if with_account else {}) for group in result.groups],
        days=day_counts_json(result.days),
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        unlocks=result.unlocks,
        undated=result.undated,
        not_counted_games=result.not_counted_games,
    )


def _account_json(group: UnlockGroup) -> dict[str, object]:
    return {"account": {"account_id": group.account_id, "name": group.account_name, "avatar_url": group.avatar_url}}


def _group_json(group: UnlockGroup) -> dict[str, object]:
    return {
        "app_id": group.app_id,
        "game_name": group.game_name,
        "header_url": group.header_url,
        "day": group.day.isoformat(),
        "count": group.count,
        "rarest_percent": group.rarest_percent,
        "first_unlocked_at": utc_iso(group.first_unlocked_at),
        "last_unlocked_at": utc_iso(group.last_unlocked_at),
        "achievements": [
            listed_achievement_json(item.achievement) | {"unlocked_at": utc_iso(item.unlocked_at)} for item in group.achievements
        ],
    }
