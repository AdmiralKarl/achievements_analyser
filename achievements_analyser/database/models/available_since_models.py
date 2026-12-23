"""Database models for the dates since when achievements are available, entered by hand. Steam does not tell them."""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

# The foreign keys below refer to tables of these modules; without them SQLAlchemy cannot set up the mappers
from achievements_analyser.database.models import game_models, user_models  # noqa: F401
from achievements_analyser.database.models.orm_base import Base


class AchievementUpdate(Base):
    """An update of a game that added achievements. One without achievements is not kept."""

    __tablename__ = "achievement_update"
    # For the foreign key of AchievementAvailableSince
    __table_args__ = (UniqueConstraint("app_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("game.app_id", ondelete="CASCADE"))
    available_since: Mapped[date]
    name: Mapped[Optional[str]]  # e.g. "1.35"
    source: Mapped[Optional[str]]  # where the date comes from, text or link
    # Who entered or last changed the row, and when. None: the user was deleted.
    entered_by: Mapped[Optional[int]] = mapped_column(ForeignKey("web_user.id", ondelete="SET NULL"))
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AchievementAvailableSince(Base):
    """The update that added an achievement. Achievements without a row have no entered date."""

    __tablename__ = "achievement_available_since"
    __table_args__ = (
        ForeignKeyConstraint(
            ["app_id", "api_name"],
            ["achievement.app_id", "achievement.api_name"],
            ondelete="CASCADE",
        ),
        # With app_id, so the update is one of the same game
        ForeignKeyConstraint(
            ["app_id", "update_id"],
            ["achievement_update.app_id", "achievement_update.id"],
            ondelete="CASCADE",
        ),
    )

    app_id: Mapped[int] = mapped_column(primary_key=True)
    api_name: Mapped[str] = mapped_column(primary_key=True)
    update_id: Mapped[int]
