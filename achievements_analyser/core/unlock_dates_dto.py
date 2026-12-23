"""When the achievements of a game were added and when accounts unlocked them, as far as it is known. Days in UTC."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Optional

from achievements_analyser.core.available_since_dto import AvailableSinceSources


@dataclass(slots=True, frozen=True)
class AchievementDates:
    """One achievement that is not archived."""

    api_name: str
    sources: AvailableSinceSources
    observed: Optional[date]  # the first day it was seen on the platform: it existed by then
    added_by: Optional[str]  # name of the update or DLC that added it


@dataclass(slots=True, frozen=True)
class Unlock:
    """An unlock of one account, or of several taken as one person."""

    day: Optional[date]  # None if the platform gave no time
    undated_by: Optional[date]  # someone has it without a time, and had it by this day


@dataclass(slots=True, frozen=True)
class GameDates:
    app_id: int
    name: Optional[str]
    achievements: Sequence[AchievementDates]
    unlocks: Mapping[int, Mapping[str, Unlock]]  # by account and api_name, only accounts that have any
