"""The achievement search (T13)."""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.api_dto.achievement_list_dto import ListedAchievement
from achievements_analyser.api_dto.api_dto import ApiDto
from achievements_analyser.core.game_enums import FoundIn


@dataclass(slots=True, frozen=True)
class AchievementSearchQuery:
    """What the search looks for; see AchievementSearchRepository.search for the rules."""

    text: str  # single spaces, none around it
    in_descriptions: bool
    app_id: Optional[int]  # only this game
    members: Optional[Collection[int]]  # only these accounts are counted (a group, T12); does not change the hits
    page: int  # from 1
    page_size: int


class AchievementHit(ListedAchievement, frozen=True):
    """A hit. A hidden description is searched too; as everywhere it is in the answer, and the frontend covers it."""

    name_english: Optional[str]
    found_in: FoundIn
    owners: Annotated[int, Meta(description="as in OpenAchievement; with a group only its members")]
    have: Annotated[int, Meta(description="as in OpenAchievement; with a group only its members")]

    @classmethod
    def of(
        cls, achievement: ListedAchievement, name_english: Optional[str], found_in: FoundIn, owners: int, have: int
    ) -> AchievementHit:
        return cls(**achievement.fields(), name_english=name_english, found_in=found_in, owners=owners, have=have)


class AchievementSearchPage(ApiDto, frozen=True):
    """Best hits first (AchievementSearchRepository)."""

    items: list[AchievementHit]
    total: Annotated[int, Meta(description="hits over all pages")]
    games: Annotated[int, Meta(description="games the hits of all pages belong to")]
    page: int
    page_size: int
