"""Shared data of the model tests."""

from datetime import UTC, datetime

import pytest

from achievements_analyser.core.game_dto import AchievementText
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.game_models import Game
from tests.factories import make_achievement, make_game, make_set


@pytest.fixture
def ck3_game() -> Game:
    """Crusader Kings III with the default set and a DLC set holding one achievement."""
    far_from_home = make_achievement(
        "fp1_01_achievement",
        global_percent=4.2,
        texts={Language.ENGLISH: AchievementText("Far from Home", "…"), Language.GERMAN: AchievementText("Fern der Heimat", "…")},
    )
    northern_lords = make_set(1, dlc_app_id=1303183, names={Language.ENGLISH: "Northern Lords"}, achievements=[far_from_home])
    return make_game(
        1158310,
        release_date=datetime(2020, 9, 1, tzinfo=UTC),
        names={Language.ENGLISH: "Crusader Kings III"},
        schema_version=34,
        schema_hash=3659228068,
        sets=[make_set(names={Language.ENGLISH: ""}), northern_lords],
    )
