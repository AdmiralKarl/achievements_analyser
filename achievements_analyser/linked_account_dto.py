"""Data classes for the player accounts a web user linked, from the repository to the web layer (CONVENTIONS.md §4)."""

from dataclasses import dataclass
from typing import Optional

from achievements_analyser.game_enums import Platform


@dataclass(slots=True, frozen=True)
class LinkedAccount:
    """A player account linked to a web user. The link proves nothing and grants no rights."""

    id: int  # player_account.id
    platform: Platform
    external_id: str  # for Steam the SteamID64 as text
    name: str  # chosen by whoever added the account
    display_name: str  # chosen by the player on the platform
    avatar_url: Optional[str]
    is_main: bool
