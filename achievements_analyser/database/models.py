"""Database models for games, achievement sets and achievements.

An achievement is identified by (app_id, api_name). Display texts (game names too) are stored per
language in separate translation tables. Which languages are allowed is fixed by the Language enum.
"""

from collections.abc import Mapping
from datetime import datetime
from types import MappingProxyType
from typing import Final, Optional

from sqlalchemy import BigInteger, DateTime, Enum, ForeignKey, ForeignKeyConstraint, func, MetaData
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from achievements_analyser.game_enums import AppType, Language

# Fixed constraint names, so Alembic migrations can find constraints again when altering them.
# MappingProxyType makes it read-only at runtime, Final protects the name itself.
NAMING_CONVENTION: Final[Mapping[str, str]] = MappingProxyType({
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
})


# PostgreSQL ENUM type "language", shared by all translation tables.
# values_callable stores the Steam name ("english") instead of the member name ("ENGLISH").
# Allowed at module level (CONVENTIONS.md §3): it is an immutable type description like the
# models themselves, and all tables must use this one object so PostgreSQL gets a single type.
LANGUAGE_TYPE: Final = Enum(Language, name="language", values_callable=lambda enum: [member.value for member in enum])


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Game(Base):
    __tablename__ = "game"

    app_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    # From the Steam store; see StoreItem for what the release dates mean during and after early access
    app_type: Mapped[AppType] = mapped_column(
        Enum(AppType, name="app_type", values_callable=lambda enum: [member.value for member in enum])
    )
    release_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    original_release_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_early_access: Mapped[bool]
    # schema_version / schema_hash from Steam; a change means achievements were added or changed.
    # The hash does not fit into a 32-bit integer, hence BigInteger.
    schema_version: Mapped[int]
    schema_hash: Mapped[int] = mapped_column(BigInteger)
    # Set by PostgreSQL (now() = start of the transaction): server_default on insert,
    # the repository assigns func.now() on every later import
    last_fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    translations: Mapped[list[GameTranslation]] = relationship(back_populates="game", cascade="all, delete-orphan")
    sets: Mapped[list[AchievementSet]] = relationship(back_populates="game", cascade="all, delete-orphan")


class GameTranslation(Base):
    __tablename__ = "game_translation"

    app_id: Mapped[int] = mapped_column(ForeignKey("game.app_id", ondelete="CASCADE"), primary_key=True)
    language: Mapped[Language] = mapped_column(LANGUAGE_TYPE, primary_key=True)
    name: Mapped[str]
    short_description: Mapped[Optional[str]]  # None: old games (e.g. Portal) have none in the store

    game: Mapped[Game] = relationship(back_populates="translations")


class AchievementSet(Base):
    """Base game (set_id 0, no DLC) or one DLC."""

    __tablename__ = "achievement_set"

    app_id: Mapped[int] = mapped_column(ForeignKey("game.app_id", ondelete="CASCADE"), primary_key=True)
    set_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    dlc_app_id: Mapped[Optional[int]]  # None for the base game
    # Removed by the developer; kept instead of deleted, because unlocks will reference it
    archived: Mapped[bool]

    game: Mapped[Game] = relationship(back_populates="sets")
    translations: Mapped[list[AchievementSetTranslation]] = relationship(back_populates="achievement_set", cascade="all, delete-orphan")
    achievements: Mapped[list[Achievement]] = relationship(back_populates="achievement_set", cascade="all, delete-orphan")


class AchievementSetTranslation(Base):
    __tablename__ = "achievement_set_translation"
    __table_args__ = (
        ForeignKeyConstraint(
            ["app_id", "set_id"],
            ["achievement_set.app_id", "achievement_set.set_id"],
            ondelete="CASCADE",
        ),
    )

    app_id: Mapped[int] = mapped_column(primary_key=True)
    set_id: Mapped[int] = mapped_column(primary_key=True)
    language: Mapped[Language] = mapped_column(LANGUAGE_TYPE, primary_key=True)
    name: Mapped[str]  # "" for the base game

    achievement_set: Mapped[AchievementSet] = relationship(back_populates="translations")


class Achievement(Base):
    """Belongs to a set, and through it to a game."""

    __tablename__ = "achievement"
    __table_args__ = (
        ForeignKeyConstraint(
            ["app_id", "set_id"],
            ["achievement_set.app_id", "achievement_set.set_id"],
            ondelete="CASCADE",
        ),
    )

    app_id: Mapped[int] = mapped_column(primary_key=True)
    api_name: Mapped[str] = mapped_column(primary_key=True)
    set_id: Mapped[int]
    hidden: Mapped[bool]
    # Removed by the developer; kept instead of deleted, because unlocks will reference it
    archived: Mapped[bool]
    icon_url: Mapped[str]
    icon_gray_url: Mapped[str]
    # Current value only, overwritten on every fetch
    global_percent: Mapped[float]

    achievement_set: Mapped[AchievementSet] = relationship(back_populates="achievements")
    translations: Mapped[list[AchievementTranslation]] = relationship(back_populates="achievement", cascade="all, delete-orphan")


class AchievementTranslation(Base):
    __tablename__ = "achievement_translation"
    __table_args__ = (
        ForeignKeyConstraint(
            ["app_id", "api_name"],
            ["achievement.app_id", "achievement.api_name"],
            ondelete="CASCADE",
        ),
    )

    app_id: Mapped[int] = mapped_column(primary_key=True)
    api_name: Mapped[str] = mapped_column(primary_key=True)
    language: Mapped[Language] = mapped_column(LANGUAGE_TYPE, primary_key=True)
    display_name: Mapped[str]
    description: Mapped[str]

    achievement: Mapped[Achievement] = relationship(back_populates="translations")
