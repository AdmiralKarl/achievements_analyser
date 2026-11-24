"""The logged-in user's own account.

    GET /api/me    → {"username": "...", "roles": ["admin", ...]}

Login, logout and password change are Flask-Security's endpoints under /api/auth (see web/security.py).
"""

from flask import Blueprint, Response, jsonify
from flask_security import auth_required, current_user

from achievements_analyser.web.security import API_PREFIX

blueprint = Blueprint("account", __name__, url_prefix=API_PREFIX)


@blueprint.get("/me")
@auth_required("session")
def me() -> Response:
    """Who is logged in. The frontend uses it to find out whether its session is still valid."""
    return jsonify(username=current_user.username, roles=sorted(role.name for role in current_user.roles))
