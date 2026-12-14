"""Which player accounts a web user linked (web_user_linked_account). Writes nothing on its own: the caller commits."""

from typing import Protocol

from sqlalchemy import delete, exists, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.me_dto import LinkedAccount
from achievements_analyser.core.account_enums import AccountVisibility
from achievements_analyser.database.models.game_models import PlayerAccount
from achievements_analyser.database.models.user_models import WebUserLinkedAccount
from achievements_analyser.database.queries.account_visibility import visibility


class LinkedAccountStore(Protocol):
    """What LinkedAccountService needs from the database. LinkedAccountRepository is the implementation."""

    def account_exists(self, account_id: int) -> bool: ...

    def linked_accounts(self, web_user_id: int) -> list[LinkedAccount]:
        """In the order they were linked."""
        ...

    def add_link(self, web_user_id: int, account_id: int, is_main: bool) -> bool:
        """False if the account was already linked; the existing link stays as it is."""
        ...

    def remove_link(self, web_user_id: int, account_id: int) -> bool:
        """False if the account was not linked."""
        ...

    def set_main(self, web_user_id: int, account_id: int, is_main: bool) -> bool:
        """Make the account the main one (any other loses it) or take it away. False if the account is not linked."""
        ...


class LinkedAccountRepository:
    def __init__(self, db_session: Session) -> None:
        self._db_session = db_session

    def account_exists(self, account_id: int) -> bool:
        return bool(self._db_session.scalar(select(exists().where(PlayerAccount.id == account_id))))

    def linked_accounts(self, web_user_id: int) -> list[LinkedAccount]:
        rows = self._db_session.execute(
            select(PlayerAccount, WebUserLinkedAccount.is_main, visibility())
            .join(WebUserLinkedAccount, WebUserLinkedAccount.account_id == PlayerAccount.id)
            .where(WebUserLinkedAccount.web_user_id == web_user_id)
            .order_by(WebUserLinkedAccount.linked_at, PlayerAccount.id)
        ).all()
        return [
            LinkedAccount(
                account_id=account.id,
                platform=account.platform,
                external_id=account.external_id,
                name=account.name,
                display_name=account.display_name,
                avatar_url=account.avatar_url,
                is_main=is_main,
                visibility=AccountVisibility(shown),
            )
            for account, is_main, shown in rows
        ]

    def add_link(self, web_user_id: int, account_id: int, is_main: bool) -> bool:
        # ON CONFLICT on the primary key only: a second main account must still fail on the partial index
        inserted = self._db_session.execute(
            insert(WebUserLinkedAccount)
            .values(web_user_id=web_user_id, account_id=account_id, is_main=is_main)
            .on_conflict_do_nothing(index_elements=[WebUserLinkedAccount.web_user_id, WebUserLinkedAccount.account_id])
            .returning(WebUserLinkedAccount.account_id)
        ).scalar_one_or_none()
        return inserted is not None

    def remove_link(self, web_user_id: int, account_id: int) -> bool:
        removed = self._db_session.execute(
            delete(WebUserLinkedAccount)
            .where(WebUserLinkedAccount.web_user_id == web_user_id, WebUserLinkedAccount.account_id == account_id)
            .returning(WebUserLinkedAccount.account_id)
        ).scalar_one_or_none()
        return removed is not None

    def set_main(self, web_user_id: int, account_id: int, is_main: bool) -> bool:
        link = (WebUserLinkedAccount.web_user_id == web_user_id, WebUserLinkedAccount.account_id == account_id)
        if not self._db_session.scalar(select(exists().where(*link))):
            return False
        if is_main:
            # First take it from the old main account, otherwise the partial unique index would refuse the update
            self._db_session.execute(
                update(WebUserLinkedAccount)
                .where(WebUserLinkedAccount.web_user_id == web_user_id, WebUserLinkedAccount.is_main, WebUserLinkedAccount.account_id != account_id)
                .values(is_main=False)
            )
        self._db_session.execute(update(WebUserLinkedAccount).where(*link).values(is_main=is_main))
        return True
