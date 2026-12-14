"""Database models for games, achievement sets and achievements, and for player accounts.

An achievement is identified by (app_id, api_name). Display texts (game names too) are stored per
language in separate translation tables. Which languages are allowed is fixed by the Language enum.

A player account (independent of the web login) owns games and has unlocked achievements. Its tables are
named after no store, so other platforms than Steam can be added later.
"""

from collections.abc import Mapping
from datetime import datetime
from types import MappingProxyType
from typing import Final, Optional

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    MetaData,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from achievements_analyser.core.game_enums import AchievementsStatus, AppType, Language, Platform, SkipReason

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
    __table_args__ = (
        # A schema has both values or none; name by NAMING_CONVENTION: ck_game_schema_state
        CheckConstraint("(schema_version IS NULL) = (schema_hash IS NULL)", name="schema_state"),
    )

    app_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    # From the Steam store; see StoreItem for what the release dates mean during and after early access
    app_type: Mapped[AppType] = mapped_column(
        Enum(AppType, name="app_type", values_callable=lambda enum: [member.value for member in enum])
    )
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
    # Current value only, overwritten on every fetch
    global_percent: Mapped[float]
    # Position in Steam's list of the game's achievements (the developer's order, e.g. story order), from 0. Sort a set's
    # achievements by it. None for achievements stored before migration 0010 until the game's next import.
    display_order: Mapped[Optional[int]]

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


class SkippedApp(Base):
    """An app the game import does not store, see SkipReason. The sync checks it again after a while.

    No foreign key to game: a skipped app is usually not in the database. A stored game can end up here too,
    e.g. when it is removed from the store; it then stays in the database with its last data.
    """

    __tablename__ = "skipped_app"

    app_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    reason: Mapped[SkipReason] = mapped_column(
        Enum(SkipReason, name="skip_reason", values_callable=lambda enum: [member.value for member in enum])
    )
    detail: Mapped[Optional[str]]
    achievement_count: Mapped[int]
    # Set by PostgreSQL: server_default on insert, the repository assigns func.now() on every later check
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlayerAccount(Base):
    """An account on a platform (for now only Steam) whose games and achievements are tracked."""

    __tablename__ = "player_account"
    __table_args__ = (UniqueConstraint("platform", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[Platform] = mapped_column(
        Enum(Platform, name="platform", values_callable=lambda enum: [member.value for member in enum])
    )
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
        Enum(AchievementsStatus, name="achievements_status", values_callable=lambda enum: [member.value for member in enum]),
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
