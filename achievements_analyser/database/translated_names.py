"""Names of games and achievements in a language, for the read-only repositories.

A missing translation falls back to English (decided in TODO.md, Analysen). Scalar subqueries instead of joins:
one value per row and language, missing means NULL. Shared by StatsRepository and AccountStatsRepository.
"""

from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import aliased

from achievements_analyser.database.models import AchievementTranslation, GameTranslation
from achievements_analyser.game_enums import Language


def game_name(app_id: ColumnElement[Any], language: Language) -> ColumnElement[str]:
    """The name of the game `app_id`; NULL only if the database has neither `language` nor English."""

    def name_in(wanted: Language) -> ColumnElement[str]:
        translation = aliased(GameTranslation)
        return select(translation.name).where(translation.app_id == app_id, translation.language == wanted).scalar_subquery()

    return func.coalesce(name_in(language), name_in(Language.ENGLISH))


def achievement_name(app_id: ColumnElement[Any], api_name: ColumnElement[Any], language: Language) -> ColumnElement[str]:
    """The display name of the achievement (`app_id`, `api_name`); NULL only if neither `language` nor English exists."""

    def name_in(wanted: Language) -> ColumnElement[str]:
        translation = aliased(AchievementTranslation)
        return (
            select(translation.display_name)
            .where(translation.app_id == app_id, translation.api_name == api_name, translation.language == wanted)
            .scalar_subquery()
        )

    return func.coalesce(name_in(language), name_in(Language.ENGLISH))
