"""Database models for player accounts: the games they own and the achievements they unlocked.

A player account is independent of the web login. Its tables are named after no store, so other platforms
than Steam can be added later.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from achievements_analyser.core.account_enums import AchievementsStatus, Platform

# The foreign keys below refer to tables of game_models; without them SQLAlchemy cannot set up the mappers
from achievements_analyser.database.models import game_models  # noqa: F401
from achievements_analyser.database.models.orm_base import Base, enum_type


class PlayerAccount(Base):
    """An account on a platform (for now only Steam) whose games and achievements are tracked."""

    __tablename__ = "player_account"
    __table_args__ = (UniqueConstraint("platform", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[Platform] = mapped_column(enum_type(Platform, "platform"))
    # The platform's id as text: SteamID64 for Steam, other platforms use e.g. hex ids
    external_id: Mapped[str]
    name: Mapped[str]  # chosen by whoever adds the account
    display_name: Mapped[str]  # chosen by the player on the platform, updated on every sync
    is_public: Mapped[bool]  # the profile page, as a stranger sees it
    # Games, playtime and achievements, as a stranger sees them. None: not found out (yet).
    game_details_public: Mapped[Optional[bool]]
    # The last sync that found out both. None until the first sync after this column was added.
    visibility_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Since when the games are no longer shown to strangers, None while they are or never were
    hidden_since: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # From the platform: when the player last went offline (still the previous one while online), None if hidden
    last_logoff: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Full URL on the platform's CDN, updated on every sync. None until the first sync after this column was added.
    avatar_url: Mapped[Optional[str]]
    last_fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    owned_games: Mapped[list[OwnedGame]] = relationship(back_populates="account", cascade="all, delete-orphan")


class OwnedGame(Base):
    __tablename__ = "owned_game"

    account_id: Mapped[int] = mapped_column(ForeignKey("player_account.id", ondelete="CASCADE"), primary_key=True)
    # RESTRICT: deleting a game must not silently delete what players own and unlocked
    app_id: Mapped[int] = mapped_column(ForeignKey("game.app_id", ondelete="RESTRICT"), primary_key=True)
    playtime_minutes: Mapped[int]
    # Playtime at the last achievement fetch: achievements are only fetched again once it changed
    achievements_playtime: Mapped[Optional[int]]
    # Last successful fetch; achievements_status is the outcome of the last attempt
    achievements_fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    achievements_status: Mapped[AchievementsStatus] = mapped_column(
        enum_type(AchievementsStatus, "achievements_status"),
        default=AchievementsStatus.PENDING,
        server_default=AchievementsStatus.PENDING.value,
    )

    account: Mapped[PlayerAccount] = relationship(back_populates="owned_games")
    unlocked_achievements: Mapped[list[UnlockedAchievement]] = relationship(
        back_populates="owned_game", cascade="all, delete-orphan"
    )


class UnlockedAchievement(Base):
    """Only unlocked achievements are stored; nothing is deleted when Steam stops reporting one."""

    __tablename__ = "unlocked_achievement"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id", "app_id"],
            ["owned_game.account_id", "owned_game.app_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["app_id", "api_name"],
            ["achievement.app_id", "achievement.api_name"],
            ondelete="RESTRICT",
        ),
    )

    account_id: Mapped[int] = mapped_column(primary_key=True)
    app_id: Mapped[int] = mapped_column(primary_key=True)
    api_name: Mapped[str] = mapped_column(primary_key=True)
    unlocked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))  # from Steam, None if unknown

    owned_game: Mapped[OwnedGame] = relationship(back_populates="unlocked_achievements")
