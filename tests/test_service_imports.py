"""The services know the platform and the database only through platform_api.py and stores.py (CONVENTIONS.md §4)."""

import subprocess
import sys

import pytest


@pytest.mark.parametrize("module", ["achievements_analyser.account_sync", "achievements_analyser.game_import", "achievements_analyser.sync_queue"])
def test_service_loads_neither_requests_nor_sqlalchemy(module: str) -> None:
    # A fresh interpreter: in this one the other tests have long imported both
    code = f"import sys, {module}; print(sorted({{'requests', 'sqlalchemy'}} & set(sys.modules)))"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)

    assert result.stdout.strip() == "[]"


@pytest.mark.parametrize(
    "module", ["achievements_analyser.crawler.steam_game_client", "achievements_analyser.crawler.steam_account_client"]
)
def test_steam_clients_know_the_rate_limit_only_through_its_protocol(module: str) -> None:
    code = f"import sys, {module}; print('redis' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)

    assert result.stdout.strip() == "False"
