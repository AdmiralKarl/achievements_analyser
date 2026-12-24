"""Since when an achievement is available: what is entered, and what is known otherwise."""

from dataclasses import dataclass
from datetime import date
from typing import Optional

from achievements_analyser.core.game_enums import AvailableSinceBasis


@dataclass(slots=True, frozen=True)
class UpdateValues:
    """What is entered about an update of a game. Two updates of a game with the same values are the same one."""

    available_since: date
    name: Optional[str]
    source: Optional[str]  # where the date comes from, text or link


@dataclass(slots=True, frozen=True)
class AvailableSinceSources:
    """The dates known for one achievement, best source first. Days in UTC."""

    entered: Optional[date]
    dlc_release: Optional[date]  # None if it is in no DLC set
    first_seen: Optional[date]  # None if it was there when the game was first imported: that date says nothing
    game_release: Optional[date]
    first_unlock: Optional[date]  # the first one of all stored accounts; the achievement existed by then

    @property
    def undated(self) -> bool:
        """Nothing tells its age. The date is a stopgap then: the achievement may have come long after the game."""
        return self.entered is None and self.dlc_release is None and self.first_seen is None

    @property
    def best(self) -> Optional[tuple[date, AvailableSinceBasis]]:
        """The date to use and what it rests on. An earlier unlock corrects an estimate, but never an entered date."""
        if self.entered is not None:
            return self.entered, AvailableSinceBasis.ENTERED
        estimates = (
            (self.dlc_release, AvailableSinceBasis.DLC_RELEASE),
            (self.first_seen, AvailableSinceBasis.FIRST_SEEN),
            (self.game_release, AvailableSinceBasis.GAME_RELEASE),
        )
        estimate = next(((day, basis) for day, basis in estimates if day is not None), None)
        if self.first_unlock is not None and (estimate is None or self.first_unlock < estimate[0]):
            return self.first_unlock, AvailableSinceBasis.FIRST_UNLOCK
        return estimate
