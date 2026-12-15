"""Roles of web users and why one may not manage another."""

from enum import StrEnum


class RoleName(StrEnum):
    """Every role the code checks. Each member must be inserted by a migration (see database/models/user_models.py)."""

    ADMIN = "admin"
    USER_MANAGER = "user_manager"
    QUEUE_MANAGER = "queue_manager"


class Refusal(StrEnum):
    """Why the logged-in user may not manage someone."""

    ADMIN = "admin"
    HAS_ROLE = "has_role"
