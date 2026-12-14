"""Roles of web users."""

from enum import StrEnum


class RoleName(StrEnum):
    """Every role the code checks. Each member must be inserted by a migration (see database/models/user_models.py)."""

    ADMIN = "admin"
    USER_MANAGER = "user_manager"
    QUEUE_MANAGER = "queue_manager"
