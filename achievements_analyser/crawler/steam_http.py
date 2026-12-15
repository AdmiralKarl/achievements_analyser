"""HTTP access shared by all Steam Web API clients."""

import logging
from collections.abc import Callable, Mapping
from typing import Any, Final, Optional

import requests

from achievements_analyser.core.platform_api import PlatformApiError
from achievements_analyser.core.rate_limit import RateLimiter, RateLimitError

logger = logging.getLogger(__name__)


class SteamApiError(PlatformApiError):
    """A request to the Steam Web API failed. The message never contains the API key."""


class SteamHttp:
    """Base class of the Steam clients: GET a JSON answer and translate every failure into SteamApiError.

    Every request first waits for the rate limiter, which all workers share.
    """

    TIMEOUT: Final = 10
    TOO_MANY_REQUESTS: Final = 429
    # Steam sends no Retry-After; a minute without calls from any worker
    COOLDOWN_SECONDS: Final = 60.0
    # What parsing an unexpected answer raises: a missing key, null instead of an object (AttributeError on .get),
    # a wrong type or value, a timestamp out of range (OSError, OverflowError)
    FORMAT_ERRORS: Final = (KeyError, TypeError, ValueError, AttributeError, OSError, OverflowError)

    def __init__(self, session: requests.Session, limiter: RateLimiter) -> None:
        self._session = session
        self._limiter = limiter

    def _get_json(self, url: str, params: dict[str, Any], headers: Optional[Mapping[str, str]] = None) -> dict[str, Any]:
        """Secrets go into `headers`: requests puts the URL with all parameters into its error messages."""
        answer = self._get(url, params, headers, self._json)
        if not isinstance(answer, dict):
            raise SteamApiError(f"The answer is not a JSON object but {type(answer).__name__}")
        return answer

    def _get[T](
        self, url: str, params: dict[str, Any], headers: Optional[Mapping[str, str]], read: Callable[[requests.Response], T]
    ) -> T:
        """`read` takes the body of a successful answer. Any failure, an error status included, raises SteamApiError."""
        try:
            self._limiter.acquire()
        except RateLimitError as error:
            raise SteamApiError(str(error)) from error
        try:
            response = self._session.get(url, params=params, headers=headers, timeout=self.TIMEOUT)
            response.raise_for_status()
            return read(response)
        except requests.RequestException as error:
            status_code = error.response.status_code if error.response is not None else None
            if status_code == self.TOO_MANY_REQUESTS:
                self._cool_down()
            raise SteamApiError(str(error), status_code) from error

    @staticmethod
    def _json(response: requests.Response) -> Any:
        try:
            return response.json()
        except requests.JSONDecodeError as error:
            # E.g. an HTML page during maintenance, with status 200
            raise SteamApiError(f"The answer is not JSON: {error}") from error

    def _cool_down(self) -> None:
        try:
            self._limiter.start_cooldown(self.COOLDOWN_SECONDS)
        except RateLimitError:
            # The 429 itself is raised anyway and retried; the next acquire() fails the same way if Redis is gone
            logger.warning("Could not start the cooldown after Steam answered 429", exc_info=True)
