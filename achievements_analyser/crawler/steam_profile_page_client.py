"""Client for Steam's community profile page in its XML form, as a stranger sees it: no API key, no cookies.

Not an official API, the format can go away. A page that cannot be read counts as not public.
"""

import logging
from http.cookiejar import DefaultCookiePolicy
from typing import Final
from xml.etree import ElementTree

import requests

from achievements_analyser.core.account_dto import ProfilePage
from achievements_analyser.core.rate_limit import RateLimiter
from achievements_analyser.crawler.steam_http import SteamHttp

logger = logging.getLogger(__name__)


class SteamProfilePageClient(SteamHttp):
    PROFILE_URL: Final = "https://steamcommunity.com/profiles/{external_id}/"
    # privacyState; the others are "friendsonly" and "private"
    PUBLIC: Final = "public"
    CLOSED_STATES: Final = frozenset({"friendsonly", "private"})
    CLOSED: Final = ProfilePage(public=False, shows_games=False)

    def __init__(self, session: requests.Session, limiter: RateLimiter) -> None:
        super().__init__(session, limiter)
        # Keeps and sends no cookie, so Steam sees a stranger on every call
        session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))

    def fetch_profile_page(self, external_id: str) -> ProfilePage:
        """Raises SteamApiError if the request fails."""
        body = self._get(self.PROFILE_URL.format(external_id=external_id), {"xml": 1}, None, self._body)
        try:
            # expat limits entity expansion, and ElementTree loads no external entities
            profile = ElementTree.fromstring(body)
        except ElementTree.ParseError as error:
            logger.warning("Profile page of account %s is not XML (%s), counted as not public", external_id, error)
            return self.CLOSED
        privacy = profile.findtext("privacyState")
        if privacy is None:
            # E.g. <response><error>The specified profile could not be found.</error></response>
            logger.warning(
                "Profile page of account %s has no privacyState (error: %r), counted as not public",
                external_id, profile.findtext("error"),
            )
            return self.CLOSED
        if privacy == self.PUBLIC:
            return ProfilePage(public=True, shows_games=profile.find("mostPlayedGames/mostPlayedGame") is not None)
        if privacy not in self.CLOSED_STATES:
            logger.warning("Profile page of account %s has privacyState %r, counted as not public", external_id, privacy)
        return self.CLOSED

    def _cool_down(self) -> None:
        """Nothing: the community pages have limits of their own, their 429 must not pause the Web API."""

    @staticmethod
    def _body(response: requests.Response) -> bytes:
        return response.content
