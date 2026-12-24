"""Database models for games, achievement sets and achievements.

An achievement is identified by (app_id, api_name). Display texts (game names too) are stored per
language in separate translation tables. Which languages are allowed is fixed by the Language enum.
"""

from datetime import datetime
from typing import Final, Optional

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, SmallInteger, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from achievements_analyser.core.game_enums import AppType, Language, SkipReason
from achievements_analyser.database.models.orm_base import Base, enum_type

# PostgreSQL ENUM type "language", shared by all translation tables.
# Allowed at module level (docs/conventions.md §3): it is an immutable type description like the
# models themselves, and all tables must use this one object so PostgreSQL gets a single type.
LANGUAGE_TYPE: Final = enum_type(Language, "language")


class Game(Base):
    __tablename__ = "game"
    __table_args__ = (
        # A schema has both values or none; name by NAMING_CONVENTION: ck_game_schema_state
        CheckConstraint("(schema_version IS NULL) = (schema_hash IS NULL)", name="schema_state"),
    )

    app_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    # From the Steam store; see StoreItem for what the release dates mean during and after early access
    app_type: Mapped[AppType] = mapped_column(enum_type(AppType, "app_type"))
    release_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    original_release_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_early_access: Mapped[bool]
    # Full URL on Steam's CDN, updated on every import. None if the store has none, or until the first import after
    # this column was added.
    header_url: Mapped[Optional[str]]
    # schema_version / schema_hash from Steam; a change means achievements were added or changed.
    # Both NULL: Steam has no achievement schema for the game (many games without achievements, e.g. RimWorld).
    # The hash does not fit into a 32-bit integer, hence BigInteger.
    schema_version: Mapped[Optional[int]]
    schema_hash: Mapped[Optional[int]] = mapped_column(BigInteger)
    # Set by PostgreSQL (now() = start of the transaction): server_default on insert,
    # the repository assigns func.now() on every later import
    last_fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # When a fetch of the global percentages last started. None until the first time.
    percentages_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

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
    """A group of achievements, as Steam shows them on the achievements page.

    The default set (set_id 0) holds the achievements without a group (no name); Steam always sends it,
    even when it is empty (Portal 2). Every other set is either one DLC (`dlc_app_id`) or a category within
    the base game (Portal 2: single player / cooperative, shapez 2: game modes). The developer defines the sets.
    """

    __tablename__ = "achievement_set"

    app_id: Mapped[int] = mapped_column(ForeignKey("game.app_id", ondelete="CASCADE"), primary_key=True)
    set_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    dlc_app_id: Mapped[Optional[int]]  # None for the default set and categories of the base game
    # Position on Steam's achievements page: sort by (display_order, set_id). Ties are common, e.g. every DLC set of Crusader Kings III has 0.
    display_order: Mapped[int]
    # Removed by the developer; kept instead of deleted, because unlocks will reference it
    archived: Mapped[bool]
    # From the store entry of dlc_app_id. None if the set is no DLC or the store never had a date.
    dlc_release_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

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
    name: Mapped[str]  # "" for the default set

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
    # Current value only, overwritten on every fetch; AchievementPercentHistory keeps the earlier ones
    global_percent: Mapped[float]
    # Position in Steam's list of the game's achievements (the developer's order, e.g. story order), from 0. Sort a set's
    # achievements by it. None for achievements stored before migration 0010 until the game's next import.
    display_order: Mapped[Optional[int]]
    # Steam's number of the achievement within the game: id of the stat * 256 + bit. None for achievements stored
    # before migration 0022 until the game's next full import.
    internal_key: Mapped[Optional[int]]
    # When the import created the row; for a game's first import that says nothing about the achievement's age.
    # None for achievements stored before migration 0022, and it stays None: their date is unknown.
    first_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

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


class AchievementPercentHistory(Base):
    """A span in which every fetch found the same global percentage and the same set for an achievement.

    Between the last_seen_at of one row and the first_seen_at of the next the percentage changed at an unknown moment.
    """

    __tablename__ = "achievement_percent_history"
    __table_args__ = (
        ForeignKeyConstraint(
            ["app_id", "api_name"],
            ["achievement.app_id", "achievement.api_name"],
            ondelete="CASCADE",
        ),
    )

    app_id: Mapped[int] = mapped_column(primary_key=True)
    api_name: Mapped[str] = mapped_column(primary_key=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # The achievement's set at that time. Steam counts other players for a DLC set than for the base game, so
    # percentages from before and after a move are not comparable.
    set_id: Mapped[int]
    # Steam sends one decimal: 61.5 % is 615
    percent_tenths: Mapped[int] = mapped_column(SmallInteger)


class SkippedAppRow(Base):
    """An app the game import does not store, see SkipReason. The sync checks it again after a while.

    No foreign key to game: a skipped app is usually not in the database. A stored game can end up here too,
    e.g. when it is removed from the store; it then stays in the database with its last data.
    """

    __tablename__ = "skipped_app"

    app_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    reason: Mapped[SkipReason] = mapped_column(enum_type(SkipReason, "skip_reason"))
    detail: Mapped[Optional[str]]
    achievement_count: Mapped[int]
    # Set by PostgreSQL: server_default on insert, the repository assigns func.now() on every later check
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
