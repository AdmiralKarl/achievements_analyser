"""docs/api.md against the app: endpoints, methods and who may call them. Its other columns are not checked."""

import re
from pathlib import Path
from typing import Final

from flask import Flask

from achievements_analyser.web.auth.access import Access, route_access

API_DOCS: Final = Path(__file__).parents[2] / "docs" / "api.md"


def _documented_routes() -> list[tuple[str, str, str]]:
    """(endpoint, method, access) of every table row that starts with a path."""
    rows = [line.split(" | ") for line in API_DOCS.read_text(encoding="utf-8").splitlines() if line.startswith("| `/")]
    # The access may have an addition, e.g. "USER (fresh login)"
    return sorted((row[0].removeprefix("| ").strip("`"), row[1], row[2].split()[0]) for row in rows)


def test_docs_list_every_endpoint_with_its_method_and_access(offline_app: Flask) -> None:
    """Also notices routes nobody asked for, e.g. Flask's static files or a registration by Flask-Security.

    If this fails after a change to the API, update docs/api.md, including the columns no test checks.
    """
    # The docs write <app_id> for <int:app_id>
    actual = [(re.sub(r"<\w+:", "<", route.rule), route.method, str(route.access)) for route in route_access(offline_app)]

    assert _documented_routes() == sorted(actual)


def test_without_login_only_public_endpoints_answer(offline_app: Flask) -> None:
    """Asks the app itself, so it also holds if the list of routes and the login gate ever disagree."""
    client = offline_app.test_client()
    answering = set()
    for route in route_access(offline_app):
        path = re.sub(r"<[^>]+>", "1", route.rule)
        if client.open(path, method=route.method).status_code != 401:
            answering.add((route.rule, route.method))

    assert answering == {(route.rule, route.method) for route in route_access(offline_app) if route.access is Access.PUBLIC}
