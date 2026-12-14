"""The services know the platform, the database and the queue only through core/platform_api.py, core/stores.py and
core/queue_control.py (CONVENTIONS.md §4)."""

import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    "module",
    [
        "achievements_analyser.services.account_sync_service",
        "achievements_analyser.services.game_import_service",
        "achievements_analyser.services.sync_queue_service",
        "achievements_analyser.services.queue_admin_service",
    ],
)
def test_service_loads_neither_requests_nor_sqlalchemy_nor_celery(module: str) -> None:
    # A fresh interpreter: in this one the other tests have long imported them
    code = f"import sys, {module}; print(sorted({{'requests', 'sqlalchemy', 'celery'}} & set(sys.modules)))"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)

    assert result.stdout.strip() == "[]"


@pytest.mark.parametrize(
    "module", ["achievements_analyser.crawler.steam_game_client", "achievements_analyser.crawler.steam_account_client"]
)
def test_steam_clients_know_the_rate_limit_only_through_its_protocol(module: str) -> None:
    code = f"import sys, {module}; print('redis' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)

    assert result.stdout.strip() == "False"
