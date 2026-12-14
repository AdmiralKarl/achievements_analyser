"""The fakes themselves: a broken fake would let the services' tests pass for the wrong reason."""

import pytest

from achievements_analyser.core.stores import Transactions
from tests.fakes import FakeTransactions


def test_fake_transactions_fit_the_protocol() -> None:
    transactions: Transactions[str] = FakeTransactions("store")

    with transactions() as store:
        assert store == "store"


def test_fake_transactions_count_commits_and_rollbacks() -> None:
    transactions = FakeTransactions("store")

    with transactions():
        assert transactions.is_open
    with pytest.raises(RuntimeError), transactions():
        raise RuntimeError

    assert (transactions.is_open, transactions.commits, transactions.rollbacks) == (False, 1, 1)


def test_a_call_in_an_open_transaction_fails() -> None:
    transactions = FakeTransactions("store")
    transactions.assert_closed("Steam")

    with transactions(), pytest.raises(AssertionError, match="Steam while a transaction is open"):
        transactions.assert_closed("Steam")


def test_nested_transactions_fail() -> None:
    transactions = FakeTransactions("store")

    with transactions(), pytest.raises(AssertionError, match="inside another"), transactions():
        pass
