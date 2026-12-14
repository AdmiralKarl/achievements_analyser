"""Serving the built frontend: index.html for app paths, hashed assets, own CSP and caching. No database needed."""

from pathlib import Path

import pytest
from flask.testing import FlaskClient
from msgspec.structs import replace
from sqlalchemy.orm import sessionmaker

from achievements_analyser.web.app import create_app
from achievements_analyser.web.views.admin_queue_views import QueueBackends
from achievements_analyser.web.views.frontend_views import ASSET_CACHE_CONTROL, FRONTEND_CSP, INDEX_CACHE_CONTROL
from tests.settings_testing import TEST_CONFIG, TEST_WEB_ENV

INDEX_HTML = '<!DOCTYPE html><html><head><script type="module" src="/assets/index-a1b2c3.js"></script></head></html>'
ASSET_JS = "console.log('app')"


@pytest.fixture
def frontend(tmp_path: Path, queue_backends: QueueBackends) -> FlaskClient:
    """An app without a database whose frontend is a small fake build in tmp_path."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (tmp_path / "assets" / "index-a1b2c3.js").write_text(ASSET_JS, encoding="utf-8")
    return create_app(replace(TEST_WEB_ENV, frontend_dir=tmp_path), sessionmaker(), TEST_CONFIG, queue_backends).test_client()


@pytest.mark.parametrize("path", ["/", "/accounts", "/accounts/76561198000000003/games"])
def test_app_paths_answer_with_index_html_without_login(frontend: FlaskClient, path: str) -> None:
    """The router of the app decides what a path shows; the login page itself is one of them."""
    response = frontend.get(path)

    assert response.status_code == 200
    assert response.mimetype == "text/html"
    assert response.get_data(as_text=True) == INDEX_HTML
    assert response.headers["Content-Security-Policy"] == FRONTEND_CSP
    assert response.headers["Cache-Control"] == INDEX_CACHE_CONTROL


def test_csp_allows_images_from_steam_only(frontend: FlaskClient) -> None:
    directives = dict(
        directive.strip().split(" ", 1) for directive in frontend.get("/").headers["Content-Security-Policy"].split(";")
    )

    assert directives["img-src"] == "'self' data: https://*.steamstatic.com"
    # Scripts, styles and connections fall back to default-src: only our own server
    assert directives["default-src"] == "'self'"
    assert not {"script-src", "style-src", "connect-src"} & directives.keys()


def test_assets_are_served_and_cached_for_good(frontend: FlaskClient) -> None:
    response = frontend.get("/assets/index-a1b2c3.js")

    assert response.status_code == 200
    assert response.mimetype == "text/javascript"
    assert response.get_data(as_text=True) == ASSET_JS
    assert response.headers["Cache-Control"] == ASSET_CACHE_CONTROL
    assert response.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize("path", ["/assets/missing.js", "/assets/../index.html", "/favicon.ico", "/accounts/robots.txt"])
def test_files_that_do_not_exist_answer_404(frontend: FlaskClient, path: str) -> None:
    """Not index.html: a missing file must not turn into an HTML page."""
    response = frontend.get(path)

    assert response.status_code == 404
    assert response.get_json()["response"]["code"] == "not_found"
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("path", ["/api", "/api/does-not-exist", "/api/me"])
def test_api_paths_never_fall_through_to_the_frontend(frontend: FlaskClient, path: str) -> None:
    response = frontend.get(path)

    assert response.status_code == 401
    assert response.is_json


def test_without_a_build_the_app_still_starts(tmp_path: Path, queue_backends: QueueBackends) -> None:
    """E.g. a fresh checkout before npm run build: the API works, the frontend answers 404."""
    client = create_app(replace(TEST_WEB_ENV, frontend_dir=tmp_path), sessionmaker(), TEST_CONFIG, queue_backends).test_client()

    assert client.get("/").status_code == 404
    assert client.get("/api/me").status_code == 401
