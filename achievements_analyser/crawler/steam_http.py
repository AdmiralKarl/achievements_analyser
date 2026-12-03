"""HTTP access shared by all Steam Web API clients."""

from typing import Any, Final, Optional

import requests


class SteamApiError(Exception):
    """A request to the Steam Web API failed. The message never contains the API key.

    status_code is the HTTP status if Steam answered with an error status, else None (no connection,
    timeout, unexpected format, ...).
    """

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class SteamHttp:
    """Base class of the Steam clients: GET a JSON answer and translate every failure into SteamApiError."""

    TIMEOUT: Final = 10

    def __init__(self, session: requests.Session) -> None:
        self._session = session

    def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        # The API key is part of the request URL, and requests puts that URL into its error messages
        # (HTTP errors as well as connection errors). So every requests error is replaced by a
        # SteamApiError with the key masked. It is raised outside the except block on purpose: that
        # way the original exception is not attached as __context__ and cannot leak the key in a traceback.
        try:
            response = self._session.get(url, params=params, timeout=self.TIMEOUT)
            response.raise_for_status()
            answer = response.json()
        except requests.JSONDecodeError as error:
            # E.g. an HTML page during maintenance, with status 200
            message, status_code = f"The answer is not JSON: {error}", None
        except requests.RequestException as error:
            message = self._redact_key(str(error), params)
            status_code = error.response.status_code if error.response is not None else None
        else:
            if isinstance(answer, dict):
                return answer
            message, status_code = f"The answer is not a JSON object but {type(answer).__name__}", None
        raise SteamApiError(message, status_code)

    @staticmethod
    def _redact_key(text: str, params: dict[str, Any]) -> str:
        key = params.get("key")
        return text.replace(key, "***") if key else text
