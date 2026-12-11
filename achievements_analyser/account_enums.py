"""Enums of player accounts that the API passes on."""

from enum import StrEnum


class AccountVisibility(StrEnum):
    """What a stranger sees of the account on the platform."""

    PUBLIC = "public"
    PROFILE_PRIVATE = "profile_private"
    GAME_DETAILS_HIDDEN = "game_details_hidden"
    UNKNOWN = "unknown"  # counts like hidden
