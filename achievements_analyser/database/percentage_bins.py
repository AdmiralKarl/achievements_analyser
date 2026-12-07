"""Bins of 0.1 % for distributions of achievements by global unlock percentage, shared by the read-only repositories.

Steam sends the percentages with one decimal, so a bin is exactly one of Steam's values; finer bins would stay empty.
The frontend merges the bins into 1 %, 5 % or 10 % without asking again.
"""

from collections.abc import Iterable
from typing import Any, Final

from sqlalchemy import ColumnElement, Integer, cast, func

# Fixed: Steam sends one decimal, and the frontend (PercentageHistogram.vue) merges whole tenths of a percent
BIN_WIDTH: Final = 0.1
BIN_COUNT: Final = 1000


def percentage_bin(global_percent: ColumnElement[Any]) -> ColumnElement[int]:
    """Index of the bin: 0.3 % is in bin 3. 100 % is in the last bin, together with 99.9 %."""
    # round(), not floor(): 0.3 / 0.1 is 2.9999999999999996 as a float and would end up in bin 2.
    # A float factor: the column is double precision, an integer would be sent as numeric.
    # least() moves 100 % into the last bin, greatest() guards against a value below 0, which Steam never sends
    rounded = cast(func.round(global_percent * 10.0), Integer)
    return func.greatest(func.least(rounded, BIN_COUNT - 1), 0)


def bin_counts(rows: Iterable[tuple[int, int]]) -> tuple[int, ...]:
    """Every bin from (bin, count) rows, also those without a row. Rows of the same bin add up."""
    counts = [0] * BIN_COUNT
    for index, count in rows:
        counts[index] += count
    return tuple(counts)
