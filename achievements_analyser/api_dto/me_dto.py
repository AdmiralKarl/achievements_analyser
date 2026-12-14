"""The logged-in web user and the player accounts they linked. A link proves nothing and grants no rights."""

from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.api_dto.api_dto import ApiDto
from achievements_analyser.core.account_enums import AccountVisibility
from achievements_analyser.core.game_enums import Platform


class LinkedAccount(ApiDto, frozen=True):
    """A player account linked to a web user."""

    account_id: int
    platform: Platform
    external_id: Annotated[str, Meta(description="the platform's id, for Steam the SteamID64")]
    name: Annotated[str, Meta(description="chosen by whoever added the account")]
    display_name: Annotated[str, Meta(description="chosen by the player on the platform")]
    avatar_url: Optional[str]
    is_main: Annotated[bool, Meta(description="at most one account of a user is the main one")]
    visibility: AccountVisibility


class Me(ApiDto, frozen=True):
    """Who is logged in. The frontend uses it to find out whether its session is still valid."""

    username: str
    roles: Annotated[list[str], Meta(description="sorted by name")]
    accounts: Annotated[list[LinkedAccount], Meta(description="in the order they were linked")]


class Freshness(ApiDto, frozen=True):
    """Asked before a dialog for a sensitive change opens. The server checks again when the change is sent."""

    fresh_seconds: Annotated[int, Meta(description="how long sensitive changes need no password prompt; 0: ask first")]
