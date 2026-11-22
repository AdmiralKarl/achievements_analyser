"""HTTP access shared by all Steam Web API clients."""

from typing import Any, Final

import requests


class SteamApiError(Exception):
    """A request to the Steam Web API failed. The message never contains the API key."""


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
        except requests.RequestException as error:
            message = self._redact_key(str(error), params)
        else:
            return response.json()
        raise SteamApiError(message)

    @staticmethod
    def _redact_key(text: str, params: dict[str, Any]) -> str:
        key = params.get("key")
        return text.replace(key, "***") if key else text
