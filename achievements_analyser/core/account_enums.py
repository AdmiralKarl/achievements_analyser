"""Enums of player accounts."""

from enum import StrEnum


class AccountVisibility(StrEnum):
    """What a stranger sees of the account on the platform."""

    PUBLIC = "public"
    PROFILE_PRIVATE = "profile_private"
    GAME_DETAILS_HIDDEN = "game_details_hidden"
    UNKNOWN = "unknown"  # counts like hidden


class Platform(StrEnum):
    """Platform a player account belongs to. The value is stored in the database.

    Only Steam for now; the account tables are named generally so that other stores can follow.
    Adding a member needs a migration with: op.execute("ALTER TYPE platform ADD VALUE '<value>'")
    test_platform_enum_in_database_matches_python_enum fails if it is missing.
    """

    STEAM = "steam"


class AchievementsStatus(StrEnum):
    """Outcome of the last attempt to fetch the unlocked achievements of an owned game (owned_game).

    The last successful fetch is achievements_fetched_at: with HIDDEN or SCHEMA_OUTDATED, the unlocks of an
    earlier fetch stay in the database.
    Adding a member needs a migration with: op.execute("ALTER TYPE achievements_status ADD VALUE '<value>'")
    test_achievements_status_enum_in_database_matches_python_enum fails if it is missing.
    """

    PENDING = "pending"  # not tried yet
    FETCHED = "fetched"  # unlocks stored (also for a game without achievements: nothing to fetch)
    HIDDEN = "hidden"  # the platform hides them (e.g. a private profile); not fetchable automatically
    SCHEMA_OUTDATED = "schema_outdated"  # the platform reported achievements the database does not know
