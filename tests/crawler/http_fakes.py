"""Stand-ins for requests in the tests of the Steam clients."""

from collections.abc import Mapping
from typing import Any, Optional, cast

import requests


class FakeResponse:
    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict[str, Any]:
        return self._data


class FakeSession:
    """Stands in for requests.Session: answers each URL with its canned JSON and records the calls.

    With error_type it raises that error instead, with the full URL in the message, just like requests does.
    """

    def __init__(
        self,
        responses: Mapping[str, dict[str, Any]],
        headers: Optional[dict[str, str]],
        error_type: Optional[type[requests.RequestException]] = None,
    ) -> None:
        self.responses = dict(responses)
        self.headers = headers  # what every request must send, e.g. the API key
        self.error_type = error_type
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def get(self, url: str, params: dict[str, Any], headers: Optional[dict[str, str]], timeout: float) -> FakeResponse:
        assert headers == self.headers
        self.calls.append((url, params))
        if self.error_type is not None:
            query = "&".join(f"{name}={value}" for name, value in params.items())
            raise self.error_type(f"failed for url: {url}?{query}")
        if url not in self.responses:
            raise AssertionError(f"unexpected url {url}")
        return FakeResponse(self.responses[url])

    def as_session(self) -> requests.Session:
        return cast(requests.Session, self)
