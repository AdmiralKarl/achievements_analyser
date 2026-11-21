from enum import StrEnum


class Language(StrEnum):
    """Languages this project supports. The value is the language name the Steam API expects.

    Adding a language is a deliberate change in three places:
    1. add a member here
    2. create a migration with: op.execute("ALTER TYPE language ADD VALUE '<value>'")
       (Alembic does not detect new enum values automatically)
    3. extend test_language_values_match_migration in tests/test_models.py
    """

    ENGLISH = "english"
    GERMAN = "german"
