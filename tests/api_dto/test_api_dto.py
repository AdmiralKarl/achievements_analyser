from datetime import UTC, datetime, timedelta, timezone
from enum import StrEnum
from typing import Optional
from zoneinfo import ZoneInfo

import pytest

from achievements_analyser.api_dto.api_dto import ApiDto, NotUtcError

BERLIN = timezone(timedelta(hours=1))


class Kind(StrEnum):
    GAME = "game"


class Inner(ApiDto, frozen=True):
    kind: Kind
    at: Optional[datetime]


class Outer(ApiDto, frozen=True):
    name: str
    inner: Inner
    items: list[Inner]
    times: dict[str, Optional[datetime]]


def test_to_json_gives_the_fields_as_builtins() -> None:
    at = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)
    outer = Outer("x", Inner(Kind.GAME, at), [Inner(Kind.GAME, None)], {"a": at, "b": None})

    assert outer.to_json() == {
        "name": "x",
        "inner": {"kind": "game", "at": "2026-12-07T10:00:00Z"},
        "items": [{"kind": "game", "at": None}],
        "times": {"a": "2026-12-07T10:00:00Z", "b": None},
    }


def test_any_time_zone_without_offset_counts_as_utc() -> None:
    at = datetime(2026, 12, 7, 10, 0, tzinfo=ZoneInfo("UTC"))

    assert Inner(Kind.GAME, at).to_json()["at"] == "2026-12-07T10:00:00Z"


NAIVE = datetime(2026, 12, 7, 10, 0)  # noqa: DTZ001 - a time without a zone is what must be refused


@pytest.mark.parametrize("at", [datetime(2026, 12, 7, 11, 0, tzinfo=BERLIN), NAIVE])
def test_times_not_in_utc_are_refused(at: datetime) -> None:
    """msgspec would write the offset instead of converting the time."""
    with pytest.raises(NotUtcError, match=r"Inner\.at"):
        Inner(Kind.GAME, at)
    with pytest.raises(NotUtcError, match=r"Outer\.times"):
        Outer("x", Inner(Kind.GAME, None), [], {"a": at})

