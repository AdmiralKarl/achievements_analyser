"""Database models for the web login: users and their roles.

Exception to CONVENTIONS.md §4: this is the only module of the database layer that imports the web library.
Flask-Security needs its UserMixin/RoleMixin on the mapped classes; the mixins only add methods, no columns.
Kept apart from game_models.py so the import and the Pyright exception below stay in this one file.

A web user is someone who logs in to the site. It is independent of the player accounts in game_models.py.
There is deliberately no email column (no mail server yet) and no login tracking (no IP addresses stored).
A web user may link player accounts (web_user_linked_account) to see pages from their point of view. A link proves
nothing and grants no rights: anyone may link any account, several users the same one (PLAN_frontend/PLAN.md, T4).

Roles are rows, but every role the code checks is a member of RoleName and is created by a migration,
never by hand: a new role needs a RoleName member plus a migration that inserts it, removing one needs a
migration that deletes it. ON DELETE CASCADE then removes only the rows in web_user_role, never a user:
the users keep their account and just lose that role. A user without any role is valid and has the
fewest rights. Never rename a role.
"""

# The mixins declare their fields with plain types (id: int) for type checkers, the models use Mapped[int].
# Flask-Security's own models switch this check off the same way.
# pyright: reportIncompatibleVariableOverride=false

from datetime import UTC, datetime
from enum import StrEnum
from typing import Final, Optional

from flask_security import RoleMixin, UserMixin
from flask_security.utils import get_message
from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Table, false, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from achievements_analyser.database.models.game_models import Base


class RoleName(StrEnum):
    """Every role the code checks. Each member must be inserted by a migration (see module docstring)."""

    ADMIN = "admin"
    USER_MANAGER = "user_manager"
    QUEUE_MANAGER = "queue_manager"


# Association table: which user has which role. Allowed at module level (CONVENTIONS.md §3) like the models.
WEB_USER_ROLE: Final = Table(
    "web_user_role",
    Base.metadata,
    Column("web_user_id", ForeignKey("web_user.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", ForeignKey("role.id", ondelete="CASCADE"), primary_key=True),
)


class Role(Base, RoleMixin):
    __tablename__ = "role"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[Optional[str]]
    # No permissions column: roles are checked by name only. RoleMixin.get_permissions() copes with
    # the missing attribute; a nullable column can be added by a migration once finer rights are needed.

    users: Mapped[list[WebUser]] = relationship(secondary=WEB_USER_ROLE, back_populates="roles")


class WebUser(Base, UserMixin):
    __tablename__ = "web_user"

    id: Mapped[int] = mapped_column(primary_key=True)
    # 32 = Flask-Security's default USERNAME_MAX_LENGTH
    username: Mapped[str] = mapped_column(String(32))
    password: Mapped[str]  # argon2 hash, never the password itself
    active: Mapped[bool]
    # Part of the session cookie; changing it logs the user out everywhere
    fs_uniquifier: Mapped[str] = mapped_column(String(64), unique=True)
    # Login lockout: counted up and reset by the web app, a lock ends by itself at locked_until
    failed_login_count: Mapped[int] = mapped_column(server_default="0")
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    roles: Mapped[list[Role]] = relationship(secondary=WEB_USER_ROLE, back_populates="users")

    def is_locked(self, form_error: Optional[list[str]] = None) -> bool:
        """Called by Flask-Security after the password was verified.

        A message must be added: with SECURITY_RETURN_GENERIC_RESPONSES Flask-Security replaces it by the same
        generic failure a wrong password gets. Without one the response would differ and tell an attacker that
        the password was right.
        """
        # Only compared, never stored, so Python's clock is fine here (CONVENTIONS.md §11 is about stored times)
        locked = self.locked_until is not None and self.locked_until > datetime.now(UTC)
        if locked and form_error is not None:
            form_error.append(get_message("GENERIC_AUTHN_FAILED")[0])
        return locked


# Login looks usernames up case-insensitively, so "Alice" and "alice" must not both exist.
# Defined after the class because it needs the column; it attaches itself to the table.
Index("ix_web_user_username_lower", func.lower(WebUser.username), unique=True)


class WebUserLinkedAccount(Base):
    """A player account a web user says is theirs. Optional, unchecked and without any rights (module docstring)."""

    __tablename__ = "web_user_linked_account"
    __table_args__ = (
        # At most one main account per web user. Having none is valid, also with linked accounts: unlinking the main
        # account does not promote another one (decided 2026-11-27).
        Index("ix_web_user_linked_account_main", "web_user_id", unique=True, postgresql_where=text("is_main")),
    )

    web_user_id: Mapped[int] = mapped_column(ForeignKey("web_user.id", ondelete="CASCADE"), primary_key=True)
    # A deleted player account just disappears from the users' links
    account_id: Mapped[int] = mapped_column(ForeignKey("player_account.id", ondelete="CASCADE"), primary_key=True, index=True)
    is_main: Mapped[bool] = mapped_column(server_default=false())
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
