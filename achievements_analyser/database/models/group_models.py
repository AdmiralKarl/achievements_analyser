"""Database models for groups: player accounts whose achievements are looked at together (T12).

Every web user sees every group and may change or delete it; `created_by` grants no rights. How many members a group
has (2 to 10) is checked by the service, not by the database. An account deleted later leaves its groups, so a group can
end up with fewer.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from achievements_analyser.database.models.game_models import Base


class AccountGroup(Base):
    __tablename__ = "account_group"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    # A deleted web user takes their groups along (decided 2026-12-03)
    created_by: Mapped[int] = mapped_column(ForeignKey("web_user.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# "Friends" and "friends" in one list could not be told apart.
# Defined after the class because it needs the column; it attaches itself to the table.
Index("ix_account_group_name_lower", func.lower(AccountGroup.name), unique=True)


class AccountGroupMember(Base):
    __tablename__ = "account_group_member"

    group_id: Mapped[int] = mapped_column(ForeignKey("account_group.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("player_account.id", ondelete="CASCADE"), primary_key=True, index=True)
