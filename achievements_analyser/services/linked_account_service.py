"""Linking player accounts to a web user: "this is me, show me the pages from my point of view".

Rules (PLAN_frontend/PLAN.md, T4, decided 2026-11-27):
- Linking is optional. Anyone may link any account in the database, several web users the same one.
- A link proves nothing and grants no rights. Nothing may ever depend on it for access while ownership is unproven.
- The first linked account becomes the main account. Unlinking the main account promotes none of the others:
  the user chooses a new one.
"""

from typing import Protocol

from achievements_analyser.api_dto.me_dto import LinkedAccount


class UnknownAccountError(LookupError):
    """There is no player account with this id."""


class AccountNotLinkedError(LookupError):
    """The web user has not linked this account."""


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


class LinkedAccountService:
    def __init__(self, store: LinkedAccountStore) -> None:
        self._store = store

    def linked_accounts(self, web_user_id: int) -> list[LinkedAccount]:
        """In the order they were linked."""
        return self._store.linked_accounts(web_user_id)

    def link(self, web_user_id: int, account_id: int) -> bool:
        """False if it was already linked (nothing changes). Raises UnknownAccountError."""
        if not self._store.account_exists(account_id):
            raise UnknownAccountError(account_id)
        is_first = not self._store.linked_accounts(web_user_id)
        return self._store.add_link(web_user_id, account_id, is_main=is_first)

    def unlink(self, web_user_id: int, account_id: int) -> None:
        """Raises AccountNotLinkedError. If it was the main account, the user has none afterwards."""
        if not self._store.remove_link(web_user_id, account_id):
            raise AccountNotLinkedError(account_id)

    def set_main(self, web_user_id: int, account_id: int, is_main: bool) -> None:
        """True: this one becomes the main account instead of the old one. False: no main account. Raises AccountNotLinkedError."""
        if not self._store.set_main(web_user_id, account_id, is_main):
            raise AccountNotLinkedError(account_id)
