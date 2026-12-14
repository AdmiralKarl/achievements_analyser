"""Parameters shared by the API endpoints, from the query and the JSON body (CONVENTIONS.md §12). Invalid values raise
ApiError.

    ?lang=<Language value>      language of names and texts; without it english
    ?account=<id>[&account=..]  only the games these accounts own (a filter on the games, not on the unlocks)
    ?page=1&page_size=50        one page of a list the server pages (CONVENTIONS.md §12)
    ?tz=Europe/Berlin           time zone in which days begin and end (T10); without it UTC

Single values of a list endpoint (filters, limits, switches) are read with the small helpers below.
"""

from collections.abc import Callable, Collection
from datetime import date
from typing import Any, Final, Optional, cast
from zoneinfo import available_timezones

from flask import request

from achievements_analyser.api_dto.stats_dto import GameFilter
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.repositories.stats_repository import StatsRepository
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.time_zones import CURRENT_NAMES

# player_account.id is a PostgreSQL integer; a larger number would make the query fail instead of finding nothing
MAX_ID: Final = 2**31 - 1
DEFAULT_LANGUAGE: Final = Language.ENGLISH
DEFAULT_TIME_ZONE: Final = "UTC"
# For cap_param. Only keeps the number sane: a game can have more achievements (Payday 2: 1342); "all" lists them.
MAX_CAP: Final = 1000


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


def time_zone_param(known_to_database: Callable[[str], bool]) -> str:
    """An IANA time zone as browsers name it, returned with its current name; 400 for any other text.

    Both lists have to know it (UnlockFeedRepository.knows_time_zone): the database's lacks second names like US/Eastern,
    Python's keeps out abbreviations and formulas ("CET-1CEST") that the database would take.
    """
    value = request.args.get("tz", DEFAULT_TIME_ZONE)
    value = CURRENT_NAMES.get(value, value)
    if value not in available_timezones() or not known_to_database(value):
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "tz"})
    return value


def id_param(name: str) -> Optional[int]:
    """An optional id (account id, app id): None without it, 400 if it is not a whole number in the integer range."""
    value = request.args.get(name)
    if value is None:
        return None
    number = _whole_number(value)
    if number is None or number > MAX_ID:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": name})
    return number


def ids_param(name: str) -> list[int]:
    """Ids in one parameter, as in ?members=7,8; 400 if it is missing or one of them is no id."""
    ids = [_whole_number(value) for value in request.args.get(name, "").split(",")]
    if not all(number is not None and number <= MAX_ID for number in ids):
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": name})
    return [number for number in ids if number is not None]


def body_value[T: (int, bool, str, list[Any])](name: str, kind: type[T]) -> T:
    """A value of the JSON body. 400 invalid_parameter if the body or the value is missing or of another type."""
    body: Optional[object] = request.get_json(silent=True)
    value = body.get(name) if isinstance(body, dict) else None
    # bool is a subclass of int in Python, but true is no account id
    if type(value) is not kind:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": name})
    return cast(T, value)


def search_param(name: str, minimum: int, maximum: int) -> str:
    """A required search text of minimum to maximum characters, without spaces around it and with single ones inside."""
    text = " ".join(request.args.get(name, "").split())
    # PostgreSQL text cannot hold NUL; the query would fail
    if not minimum <= len(text) <= maximum or "\0" in text:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": name})
    return text


def page_params(default_size: int, max_size: int) -> tuple[int, int]:
    """(page, page_size): page from 1, page_size from 1 to max_size. 400 for anything else."""
    page = _int_param("page", 1, 1, MAX_ID)
    return page, _int_param("page_size", default_size, 1, max_size)


def limit_param(default: int, maximum: int) -> int:
    """?limit=N for a top list: 1 to maximum."""
    return _int_param("limit", default, 1, maximum)


def cap_param(name: str, default: Optional[int]) -> Optional[int]:
    """At most N rows of something (e.g. per game): a whole number from 1 to MAX_CAP, or "all" for no limit (None)."""
    value = request.args.get(name)
    if value is None:
        return default
    if value == "all":
        return None
    number = _whole_number(value)
    if number is None or not 1 <= number <= MAX_CAP:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": name})
    return number


def choice_param(name: str, allowed: Collection[str], default: str) -> str:
    """One of the allowed values; 400 for any other."""
    value = request.args.get(name, default)
    if value not in allowed:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": name})
    return value


def flag_param(name: str) -> bool:
    """A switch: "1" or "true" is on, "0" or "false" (or missing) is off; 400 for anything else."""
    value = request.args.get(name, "0")
    if value not in ("0", "1", "true", "false"):
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": name})
    return value in ("1", "true")


def optional_int_param(name: str, minimum: int, maximum: int) -> Optional[int]:
    """None without it; 400 unless it is a whole number from minimum to maximum."""
    return _int_param(name, minimum, minimum, maximum) if name in request.args else None


def date_param(name: str) -> Optional[date]:
    """An optional day as 2026-12-01: None without it, 400 for anything else."""
    value = request.args.get(name)
    if value is None:
        return None
    # fromisoformat() alone would accept other ISO forms too, such as 20261201 or 2026-W49-2
    if len(value) == 10 and value[4] == value[7] == "-" and value.isascii():
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": name})


def _int_param(name: str, default: int, minimum: int, maximum: int) -> int:
    value = request.args.get(name)
    if value is None:
        return default
    number = _whole_number(value)
    if number is None or not minimum <= number <= maximum:
        raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": name})
    return number


def _whole_number(value: str) -> Optional[int]:
    # isdigit() alone would accept "²" or "٣"; only plain ASCII digits are a number. The length keeps int() cheap.
    if not (value.isascii() and value.isdigit()) or len(value) > 12:
        return None
    return int(value)
