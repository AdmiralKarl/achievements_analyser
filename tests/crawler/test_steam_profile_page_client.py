"""SteamProfilePageClient with a real requests.Session, so cookies and errors are exactly those of requests."""

import logging
from io import BytesIO
from typing import Any, Optional

import pytest
import requests
from requests.adapters import BaseAdapter

from achievements_analyser.core.account_dto import ProfilePage
from achievements_analyser.crawler.steam_http import SteamApiError
from achievements_analyser.crawler.steam_profile_page_client import SteamProfilePageClient
from tests.fakes import FakeRateLimiter

STEAM_ID = "76561198000000003"

# Shortened from the real page of a public profile (2026-12-11)
PUBLIC_PAGE = b"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><profile>
	<steamID64>76561198000000003</steamID64>
	<steamID><![CDATA[Dave6767]]></steamID>
	<onlineState>offline</onlineState>
	<privacyState>public</privacyState>
	<visibilityState>3</visibilityState>
	<hoursPlayed2Wk>0.0</hoursPlayed2Wk>
	<mostPlayedGames>
		<mostPlayedGame>
			<gameName><![CDATA[Crusader Kings III]]></gameName>
			<gameLink><![CDATA[https://steamcommunity.com/app/1158310]]></gameLink>
			<hoursPlayed>6.6</hoursPlayed>
			<hoursOnRecord>367</hoursOnRecord>
			<statsName><![CDATA[1158310]]></statsName>
		</mostPlayedGame>
	</mostPlayedGames>
</profile>"""


def page(privacy: str) -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><profile>
	<steamID64>{STEAM_ID}</steamID64>
	<privacyState>{privacy}</privacyState>
	<hoursPlayed2Wk>0.0</hoursPlayed2Wk>
</profile>""".encode()


class FakeCommunity(BaseAdapter):
    """Answers every request with the same body and a cookie, or without a body fails to connect."""

    def __init__(self, body: Optional[bytes], status: int = 200) -> None:
        super().__init__()
        self._body = body
        self._status = status
        self.requests: list[requests.PreparedRequest] = []

    def send(self, request: requests.PreparedRequest, *args: Any, **kwargs: Any) -> requests.Response:
        self.requests.append(request)
        if self._body is None:
            raise requests.ConnectionError(f"No connection: {request.url}", request=request)
        response = requests.Response()
        response.status_code = self._status
        response.raw = BytesIO(self._body)
        response.url = request.url or ""
        response.request = request
        response.headers["Set-Cookie"] = "sessionid=abc123; Path=/; Secure"
        # requests reads the cookies of a response from its raw headers
        response.raw._original_response = _RawHeaders(response.headers)
        return response

    def close(self) -> None:
        pass


class _RawHeaders:
    """What http.cookiejar asks the raw response for."""

    def __init__(self, headers: Any) -> None:
        self.msg = self
        self._headers = headers

    def get_all(self, name: str, default: list[str]) -> list[str]:
        value = self._headers.get(name)
        return [value] if value is not None else default


def _client(body: Optional[bytes], status: int = 200, limiter: Optional[FakeRateLimiter] = None) -> tuple[SteamProfilePageClient, FakeCommunity]:
    community = FakeCommunity(body, status)
    session = requests.Session()
    session.mount("https://", community)
    return SteamProfilePageClient(session, limiter or FakeRateLimiter()), community


def test_public_page_with_recently_played_games() -> None:
    client, community = _client(PUBLIC_PAGE)

    assert client.fetch_profile_page(STEAM_ID) == ProfilePage(public=True, shows_games=True)
    [request] = community.requests
    assert request.url == f"https://steamcommunity.com/profiles/{STEAM_ID}/?xml=1"
    assert "x-webapi-key" not in request.headers


def test_public_page_without_games_proves_nothing_about_them() -> None:
    # Steam leaves the block out for hidden game details, with hoursPlayed2Wk 0.0
    client, _ = _client(page("public"))

    assert client.fetch_profile_page(STEAM_ID) == ProfilePage(public=True, shows_games=False)


@pytest.mark.parametrize("privacy", ["friendsonly", "private"])
def test_closed_pages(privacy: str, caplog: pytest.LogCaptureFixture) -> None:
    client, _ = _client(page(privacy))

    assert client.fetch_profile_page(STEAM_ID) == ProfilePage(public=False, shows_games=False)
    assert caplog.records == []


@pytest.mark.parametrize(
    "body",
    [
        b"<!DOCTYPE html><html><body>Steam is down for maintenance</body></html>",
        b"",
        b'<?xml version="1.0" encoding="UTF-8"?><response><error><![CDATA[The specified profile could not be found.]]></error></response>',
        page("everyone"),
    ],
)
def test_a_page_that_cannot_be_read_counts_as_not_public_and_is_logged(body: bytes, caplog: pytest.LogCaptureFixture) -> None:
    client, _ = _client(body)

    with caplog.at_level(logging.WARNING):
        assert client.fetch_profile_page(STEAM_ID) == ProfilePage(public=False, shows_games=False)
    assert STEAM_ID in caplog.text


def test_no_cookie_is_kept_or_sent() -> None:
    client, community = _client(PUBLIC_PAGE)

    client.fetch_profile_page(STEAM_ID)
    client.fetch_profile_page(STEAM_ID)

    assert "Cookie" not in community.requests[1].headers


def test_every_request_waits_for_the_limiter() -> None:
    limiter = FakeRateLimiter()
    client, _ = _client(PUBLIC_PAGE, limiter=limiter)

    client.fetch_profile_page(STEAM_ID)

    assert limiter.acquired == 1


def test_too_many_requests_raise_without_pausing_the_web_api() -> None:
    limiter = FakeRateLimiter()
    client, _ = _client(b"<html>", 429, limiter)

    with pytest.raises(SteamApiError) as caught:
        client.fetch_profile_page(STEAM_ID)

    assert caught.value.status_code == 429
    assert limiter.cooldowns == []


@pytest.mark.parametrize(("body", "status", "expected_status"), [(b"<html>", 503, 503), (None, 0, None)])
def test_failed_requests_raise(body: Optional[bytes], status: int, expected_status: Optional[int]) -> None:
    client, _ = _client(body, status)

    with pytest.raises(SteamApiError) as caught:
        client.fetch_profile_page(STEAM_ID)

    assert caught.value.status_code == expected_status
