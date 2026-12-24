"""Since when the achievements of a game are available, for entering the dates. All dates are days in UTC.

Archived achievements are left out. Texts are in the requested language, else English; null only if the database has
neither.
"""

from datetime import date
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.api_dto.api_dto import ApiDto
from achievements_analyser.core.available_since_dto import AvailableSinceSources
from achievements_analyser.core.game_enums import AvailableSinceBasis


class GameUpdate(ApiDto, frozen=True):
    """An update of the game that added achievements, entered by a user."""

    update_id: int
    available_since: date
    name: Optional[str]
    source: Annotated[Optional[str], Meta(description="where the date comes from; free text, may be a link")]


class DatedSet(ApiDto, frozen=True):
    set_id: Annotated[int, Meta(description="0 is the default set (name \"\")")]
    name: Optional[str]
    dlc_app_id: Annotated[Optional[int], Meta(description="a DLC; null for the default set and categories of the base game")]
    dlc_release: Annotated[Optional[date], Meta(description="null if it is no DLC or the store has no date")]


class DatedAchievement(ApiDto, frozen=True):
    api_name: str
    name: Optional[str]
    description: Optional[str]
    icon_url: str
    set_id: int
    update_id: Annotated[Optional[int], Meta(description="the entered update; null without an entered date")]
    first_seen: Annotated[Optional[date], Meta(description="null if it was there when the game was first imported")]
    first_unlock: Annotated[Optional[date], Meta(description="the first unlock of all stored accounts, private ones too")]
    available_since: Annotated[Optional[date], Meta(description="the best known date; null if there is none at all")]
    basis: Annotated[Optional[AvailableSinceBasis], Meta(description="what available_since rests on")]
    undated: Annotated[
        bool, Meta(description="nothing tells the achievement's age; available_since is only a stopgap, mostly the game's release")
    ]

    @classmethod
    def of_sources(
        cls,
        *,
        api_name: str,
        name: Optional[str],
        description: Optional[str],
        icon_url: str,
        set_id: int,
        update_id: Optional[int],
        sources: AvailableSinceSources,
    ) -> DatedAchievement:
        available_since, basis = sources.best or (None, None)
        return cls(
            api_name=api_name,
            name=name,
            description=description,
            icon_url=icon_url,
            set_id=set_id,
            update_id=update_id,
            first_seen=sources.first_seen,
            first_unlock=sources.first_unlock,
            available_since=available_since,
            basis=basis,
            undated=sources.undated,
        )


class GameAvailableSince(ApiDto, frozen=True):
    app_id: int
    name: Optional[str]
    game_release: Annotated[Optional[date], Meta(description="the start of early access, if the store tells it")]
    sets: Annotated[list[DatedSet], Meta(description="only those of the achievements below")]
    updates: Annotated[list[GameUpdate], Meta(description="the newest first")]
    achievements: Annotated[list[DatedAchievement], Meta(description="in Steam's order, across the sets")]
