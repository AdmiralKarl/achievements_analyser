from datetime import date
from typing import Final, Optional

import pytest

from achievements_analyser.core.available_since_dto import AvailableSinceSources
from achievements_analyser.core.game_enums import AvailableSinceBasis

EARLY, GAME, DLC, SEEN, ENTERED, LATE = (date(year, 1, 1) for year in range(2015, 2021))
BASIS: Final = AvailableSinceBasis


def _sources(
    entered: Optional[date] = None,
    dlc: Optional[date] = None,
    seen: Optional[date] = None,
    game: Optional[date] = GAME,
    unlock: Optional[date] = None,
) -> AvailableSinceSources:
    return AvailableSinceSources(entered=entered, dlc_release=dlc, first_seen=seen, game_release=game, first_unlock=unlock)


@pytest.mark.parametrize(
    ("sources", "expected"),
    [
        (_sources(ENTERED, DLC, SEEN), (ENTERED, BASIS.ENTERED)),
        (_sources(None, DLC, SEEN), (DLC, BASIS.DLC_RELEASE)),
        (_sources(None, None, SEEN), (SEEN, BASIS.FIRST_SEEN)),
        (_sources(), (GAME, BASIS.GAME_RELEASE)),
        (_sources(game=None), None),
    ],
)
def test_the_best_source_wins(sources: AvailableSinceSources, expected: Optional[tuple[date, AvailableSinceBasis]]) -> None:
    assert sources.best == expected


@pytest.mark.parametrize(
    ("sources", "expected"),
    [
        (_sources(None, DLC, unlock=EARLY), (EARLY, BASIS.FIRST_UNLOCK)),
        (_sources(unlock=EARLY), (EARLY, BASIS.FIRST_UNLOCK)),
        (_sources(game=None, unlock=LATE), (LATE, BASIS.FIRST_UNLOCK)),
        (_sources(None, DLC, unlock=LATE), (DLC, BASIS.DLC_RELEASE)),
        (_sources(None, DLC, unlock=DLC), (DLC, BASIS.DLC_RELEASE)),
        (_sources(ENTERED, unlock=EARLY), (ENTERED, BASIS.ENTERED)),
    ],
)
def test_an_earlier_unlock_corrects_estimates_only(sources: AvailableSinceSources, expected: tuple[date, AvailableSinceBasis]) -> None:
    assert sources.best == expected


@pytest.mark.parametrize(
    ("sources", "undated"),
    [
        (_sources(), True),
        # An unlock tells only that the achievement existed by then
        (_sources(unlock=EARLY), True),
        (_sources(ENTERED), False),
        (_sources(None, DLC), False),
        (_sources(None, None, SEEN), False),
    ],
)
def test_undated_without_a_source_that_tells_the_age(sources: AvailableSinceSources, undated: bool) -> None:
    assert sources.undated is undated
