"""Data classes of the achievement search (T13), from the repository to the web layer (CONVENTIONS.md §4)."""

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum
from typing import Optional

from achievements_analyser.dto.achievement_list import ListedAchievement


class FoundIn(StrEnum):
    """Which text of an achievement the search matched; the best one, if several do."""

    NAME = "name"  # as shown: in the requested language, else English
    NAME_ENGLISH = "name_english"  # only the English name, which is not the one shown
    DESCRIPTION = "description"


@dataclass(slots=True, frozen=True)
class AchievementSearchQuery:
    """What the search looks for; see AchievementSearchRepository.search for the rules."""

    text: str  # single spaces, none around it
    in_descriptions: bool
    app_id: Optional[int]  # only this game
    members: Optional[Collection[int]]  # only these accounts are counted (a group, T12); does not change the hits
    page: int  # from 1
    page_size: int


@dataclass(slots=True, frozen=True)
class AchievementHit:
    achievement: ListedAchievement
    name_english: Optional[str]
    found_in: FoundIn
    owners: int  # public accounts that started the game: the "n" of "k of n"
    have: int  # of those, how many have the achievement


@dataclass(slots=True, frozen=True)
class AchievementSearchPage:
    items: list[AchievementHit]
    total: int  # hits over all pages
    games: int  # games these hits belong to
    page: int
    page_size: int
