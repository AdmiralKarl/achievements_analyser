"""HTTP access shared by all Steam Web API clients."""

from collections.abc import Mapping
from typing import Any, Final, Optional

import requests

from achievements_analyser.platform_api import PlatformApiError


class SteamApiError(PlatformApiError):
    """A request to the Steam Web API failed. The message never contains the API key."""


class SteamHttp:
    """Base class of the Steam clients: GET a JSON answer and translate every failure into SteamApiError."""

    TIMEOUT: Final = 10
    # What parsing an unexpected answer raises: a missing key, null instead of an object (AttributeError on .get),
    # a wrong type or value, a timestamp out of range (OSError, OverflowError)
    FORMAT_ERRORS: Final = (KeyError, TypeError, ValueError, AttributeError, OSError, OverflowError)

    def __init__(self, session: requests.Session) -> None:
        self._session = session

    def _get_json(self, url: str, params: dict[str, Any], headers: Optional[Mapping[str, str]] = None) -> dict[str, Any]:
        """Secrets go into `headers`: requests puts the URL with all parameters into its error messages."""
        try:
            response = self._session.get(url, params=params, headers=headers, timeout=self.TIMEOUT)
            response.raise_for_status()
            answer = response.json()
        except requests.JSONDecodeError as error:
            # E.g. an HTML page during maintenance, with status 200
            raise SteamApiError(f"The answer is not JSON: {error}") from error
        except requests.RequestException as error:
            status_code = error.response.status_code if error.response is not None else None
            raise SteamApiError(str(error), status_code) from error
        if not isinstance(answer, dict):
            raise SteamApiError(f"The answer is not a JSON object but {type(answer).__name__}")
        return answer
