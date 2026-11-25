"""Query parameters shared by the API endpoints (CONVENTIONS.md §12). Invalid values raise ApiError.

    ?lang=<Language value>      language of names and texts; without it english
    ?account=<id>[&account=..]  only the games these accounts own (a filter on the games, not on the unlocks)
"""

from typing import Final

from flask import request

from achievements_analyser.database.stats_repository import StatsRepository
from achievements_analyser.game_enums import Language
from achievements_analyser.stats_dto import GameFilter
from achievements_analyser.web.errors import ApiError, ErrorCode

# player_account.id is a PostgreSQL integer; a larger number would make the query fail instead of finding nothing
MAX_ID: Final = 2**31 - 1
DEFAULT_LANGUAGE: Final = Language.ENGLISH


def language_param() -> Language:
    """400 for a value that is not a Language value."""
    value = request.args.get("lang")
    if value is None:
        return DEFAULT_LANGUAGE
    try:
        return Language(value)
    except ValueError:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "lang"}) from None


def game_filter_param(stats: StatsRepository) -> GameFilter:
    """400 for an id that is not a whole number within the integer range, 404 if one of the accounts does not exist."""
    values = request.args.getlist("account")
    if not values:
        return GameFilter()
    # isdigit() alone would accept "²" or "٣"; only plain ASCII digits are an id
    if not all(value.isascii() and value.isdigit() for value in values):
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "account"})
    account_ids = frozenset(int(value) for value in values)
    if max(account_ids) > MAX_ID:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "account"})
    if stats.known_accounts(account_ids) != account_ids:
        raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "account"})
    return GameFilter(account_ids=account_ids)
