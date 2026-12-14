"""SteamHttp with a real requests.Session, so errors and answers are exactly those of requests."""

from io import BytesIO
from typing import Any, Optional

import pytest
import requests
from requests.adapters import BaseAdapter

from achievements_analyser.core.rate_limit import RateLimitError
from achievements_analyser.crawler.steam_http import SteamApiError, SteamHttp
from tests.fakes import FakeRateLimiter

URL = "https://api.steampowered.com/Test"
API_KEY = "SECRET123"


class FakeSteamAdapter(BaseAdapter):
    """Answers every request with the same body, or without one fails to connect."""

    def __init__(self, body: Optional[bytes], status: int) -> None:
        super().__init__()
        self._body = body
        self._status = status
        self.requests = 0

    def send(self, request: requests.PreparedRequest, *args: Any, **kwargs: Any) -> requests.Response:
        self.requests += 1
        if self._body is None:
            raise requests.ConnectionError(f"No connection: {request.url}", request=request)
        response = requests.Response()
        response.status_code = self._status
        response.raw = BytesIO(self._body)
        response.url = request.url or ""
        response.request = request
        return response

    def close(self) -> None:
        pass


class Client(SteamHttp):
    def fetch(self) -> dict[str, Any]:
        return self._get_json(URL, {"appid": 620}, {"x-webapi-key": API_KEY})


def _client(body: Optional[bytes], status: int = 200, limiter: Optional[FakeRateLimiter] = None) -> Client:
    session = requests.Session()
    session.mount("https://", FakeSteamAdapter(body, status))
    return Client(session, limiter or FakeRateLimiter())


def test_answer_is_the_json_object() -> None:
    assert _client(b'{"response": {"total": 1}}').fetch() == {"response": {"total": 1}}


@pytest.mark.parametrize(
    "body",
    [b"<!DOCTYPE html><title>Steam is down for maintenance</title>", b"", b"[]", b"null", b'"text"', b"\xff\xfe"],
)
def test_anything_but_a_json_object_is_a_steam_api_error(body: bytes) -> None:
    with pytest.raises(SteamApiError, match="answer is not") as caught:
        _client(body).fetch()

    assert caught.value.status_code is None


@pytest.mark.parametrize(("body", "status", "expected_status"), [(b"{}", 403, 403), (b"<html>", 502, 502), (None, 0, None)])
def test_failed_requests_keep_the_status(body: Optional[bytes], status: int, expected_status: Optional[int]) -> None:
    with pytest.raises(SteamApiError) as caught:
        _client(body, status).fetch()

    assert caught.value.status_code == expected_status


@pytest.mark.parametrize(("body", "status"), [(b"<html>", 200), (b"{}", 500), (None, 0)])
def test_the_key_in_the_header_is_in_no_message(body: Optional[bytes], status: int) -> None:
    """Neither in ours nor in the error of requests, which a traceback prints too."""
    with pytest.raises(SteamApiError) as caught:
        _client(body, status).fetch()

    assert caught.value.__cause__ is not None
    assert API_KEY not in str(caught.value)
    assert API_KEY not in str(caught.value.__cause__)


def test_every_request_waits_for_the_limiter() -> None:
    limiter = FakeRateLimiter()
    client = _client(b"{}", limiter=limiter)

    client.fetch()
    client.fetch()

    assert limiter.acquired == 2


def test_no_request_without_permission_from_the_limiter() -> None:
    steam = FakeSteamAdapter(b"{}", 200)
    session = requests.Session()
    session.mount("https://", steam)
    client = Client(session, FakeRateLimiter(RateLimitError("no token")))

    with pytest.raises(SteamApiError, match="no token") as caught:
        client.fetch()

    assert caught.value.status_code is None
    assert steam.requests == 0


def test_too_many_requests_starts_the_cooldown() -> None:
    limiter = FakeRateLimiter()

    with pytest.raises(SteamApiError) as caught:
        _client(b"{}", 429, limiter).fetch()

    assert caught.value.status_code == 429
    assert limiter.cooldowns == [SteamHttp.COOLDOWN_SECONDS]


@pytest.mark.parametrize("status", [403, 500, 503])
def test_other_errors_start_no_cooldown(status: int) -> None:
    limiter = FakeRateLimiter()

    with pytest.raises(SteamApiError):
        _client(b"{}", status, limiter).fetch()

    assert limiter.cooldowns == []


class BrokenCooldown(FakeRateLimiter):
    def start_cooldown(self, seconds: float) -> None:
        raise RateLimitError("Redis is not reachable")


def test_a_failed_cooldown_still_raises_the_429() -> None:
    with pytest.raises(SteamApiError) as caught:
        _client(b"{}", 429, BrokenCooldown()).fetch()

    assert caught.value.status_code == 429
