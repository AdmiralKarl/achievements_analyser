"""The logged-in web user and the player accounts they linked. A link proves nothing and grants no rights."""

from typing import Annotated

from msgspec import Meta

from achievements_analyser.api_dto.account_stats_dto import AccountBase
from achievements_analyser.api_dto.api_dto import ApiDto
from achievements_analyser.core.user_enums import RoleName


class LinkedAccount(AccountBase, frozen=True):
    """A player account linked to a web user."""

    is_main: Annotated[bool, Meta(description="at most one account of a user is the main one")]


class Me(ApiDto, frozen=True):
    """Who is logged in. The frontend uses it to find out whether its session is still valid."""

    username: str
    roles: Annotated[list[RoleName], Meta(description="sorted by name")]
    accounts: Annotated[list[LinkedAccount], Meta(description="in the order they were linked")]


class Freshness(ApiDto, frozen=True):
    """Asked before a dialog for a sensitive change opens. The server checks again when the change is sent."""

    fresh_seconds: Annotated[int, Meta(description="how long sensitive changes need no password prompt; 0: ask first")]
