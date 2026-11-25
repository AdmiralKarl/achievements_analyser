"""Enums around games and player accounts. Each one is stored as a PostgreSQL ENUM type."""

from enum import StrEnum


class Language(StrEnum):
    """Languages this project supports. The value is the language name the Steam API expects.

    The same languages are the languages of the web interface. Adding one is a deliberate change in three places:
    1. add a member here
    2. create a migration with: op.execute("ALTER TYPE language ADD VALUE '<value>'")
       (Alembic does not detect new enum values automatically)
    3. add frontend/src/locales/<value>.json with every message translated, including its own
       BCP 47 code and name under "language" (e.g. "de", "Deutsch")

    test_language_enum_in_database_matches_python_enum fails if step 2 is missing,
    tests/test_frontend_locales.py if step 3 is.
    """

    ENGLISH = "english"
    GERMAN = "german"


class AppType(StrEnum):
    """Kinds of Steam apps (Steam's EStoreAppType) this project stores: only those that can have achievements.

    The database type has exactly these values, so other kinds (music, video, DLC, tools, ...) cannot end up
    in the database at all; the Steam client rejects them already with UnsupportedAppTypeError.
    DLC achievements are not lost: Steam lists them with the base game, in a DLC set or in set 0.

    Adding a member is a deliberate change in two places:
    1. add it here and move its number from SteamGameClient.UNSUPPORTED_APP_TYPES to APP_TYPES
    2. create a migration with: op.execute("ALTER TYPE app_type ADD VALUE '<value>'")

    test_app_type_enum_in_database_matches_python_enum fails if step 2 is missing.
    """

    GAME = "game"
    DEMO = "demo"
    MOD = "mod"  # e.g. Portal Stories: Mel, 28 achievements
    SOFTWARE = "software"  # e.g. Wallpaper Engine, 17 achievements
    BETA = "beta"


class SkipReason(StrEnum):
    """Why the game import does not store an app. The value is stored in the database (skipped_app).

    Adding a member needs a migration with: op.execute("ALTER TYPE skip_reason ADD VALUE '<value>'")
    test_skip_reason_enum_in_database_matches_python_enum fails if it is missing.
    """

    STORE_UNAVAILABLE = "store_unavailable"  # the Steam store has no visible entry (delisted, hidden, no such app)
    UNSUPPORTED_TYPE = "unsupported_type"  # a kind of app this project does not store (DLC, music, advertising, ...)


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
    earlier fetch stay in the database. Analyses count only games fetched at least once (CONVENTIONS.md §12).
    Adding a member needs a migration with: op.execute("ALTER TYPE achievements_status ADD VALUE '<value>'")
    test_achievements_status_enum_in_database_matches_python_enum fails if it is missing.
    """

    PENDING = "pending"  # not tried yet
    FETCHED = "fetched"  # unlocks stored (also for a game without achievements: nothing to fetch)
    HIDDEN = "hidden"  # the platform hides them (e.g. a private profile); not fetchable automatically
    SCHEMA_OUTDATED = "schema_outdated"  # the platform reported achievements the database does not know
