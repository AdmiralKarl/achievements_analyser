from enum import StrEnum


class Language(StrEnum):
    """Languages this project supports. The value is the language name the Steam API expects.

    Adding a language is a deliberate change in two places:
    1. add a member here
    2. create a migration with: op.execute("ALTER TYPE language ADD VALUE '<value>'")
       (Alembic does not detect new enum values automatically)

    test_language_enum_in_database_matches_python_enum fails if step 2 is missing.
    """

    ENGLISH = "english"
    GERMAN = "german"
