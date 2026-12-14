"""Serves the built Vue frontend (frontend/dist): index.html for every app path, the files in assets/.

Reachable without a login (see web/auth/access.py): the login page is part of the app. Without a login the bundle
reveals the page structure, but no data; all data comes from /api, which stays locked.
"""

import logging
from pathlib import Path
from typing import Final

from flask import Blueprint, Flask, Response, abort, send_from_directory

from achievements_analyser.web.auth.security import API_PREFIX

logger = logging.getLogger(__name__)

# Stricter than nothing, looser than the API's "default-src 'none'": the page loads its own script and CSS.
# data: images are Bootstrap's inline SVG icons (e.g. the arrow of a select box).
# Steam pictures (achievement icons, avatars, store headers) come straight from Steam's CDN. A wildcard, because
# Steam's hosts differ by kind and CDN (shared.akamai, shared.fastly, avatars.fastly, ...) and may change; it only
# allows images, no scripts or connections.
FRONTEND_CSP: Final = (
    "default-src 'self'; img-src 'self' data: https://*.steamstatic.com; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
# Vite puts a content hash into every asset name, so a changed file gets a new name: safe to cache forever,
# also during development. index.html itself is always revalidated, it names the current assets.
ASSET_CACHE_CONTROL: Final = "public, max-age=31536000, immutable"
INDEX_CACHE_CONTROL: Final = "no-cache"

FRONTEND_ENDPOINTS: Final = frozenset({"frontend.index", "frontend.app_path", "frontend.asset"})


def init_frontend(app: Flask, frontend_dir: Path) -> None:
    if not (frontend_dir / "index.html").is_file():
        logger.warning("No frontend build in %s; run npm run build (or npm run watch) in frontend/", frontend_dir)
    app.register_blueprint(_blueprint(frontend_dir))


def _blueprint(frontend_dir: Path) -> Blueprint:
    blueprint = Blueprint("frontend", __name__)

    @blueprint.get("/assets/<path:filename>")
    def asset(filename: str) -> Response:
        # send_from_directory refuses paths that leave the folder (e.g. ../)
        response = send_from_directory(frontend_dir / "assets", filename)
        response.headers["Cache-Control"] = ASSET_CACHE_CONTROL
        return response

    @blueprint.get("/")
    def index() -> Response:
        return _index_html(frontend_dir)

    @blueprint.get("/<path:path>")
    def app_path(path: str) -> Response:
        # The router of the app decides what a path shows. Not for the API (unknown API paths stay errors)
        # and not for file names like favicon.ico, which would otherwise get HTML instead of a 404.
        if f"/{path}" == API_PREFIX or f"/{path}".startswith(f"{API_PREFIX}/") or "." in path.rsplit("/", 1)[-1]:
            abort(404)
        return _index_html(frontend_dir)

    return blueprint


def _index_html(frontend_dir: Path) -> Response:
    response = send_from_directory(frontend_dir, "index.html")
    response.headers["Content-Security-Policy"] = FRONTEND_CSP
    response.headers["Cache-Control"] = INDEX_CACHE_CONTROL
    return response
