"""Command line entry point and composition root (CONVENTIONS.md §2).

    python -m achievements_analyser.cli import-game <app_id> [<app_id> ...]
    python -m achievements_analyser.cli sync-account <SteamID64 | profile URL> [--name NAME]
"""

import argparse
import logging
from collections import Counter
from collections.abc import Callable, Sequence
from typing import Optional

import requests
from sqlalchemy.orm import Session, sessionmaker

from achievements_analyser.account_sync import AccountSyncService, LinkResult
from achievements_analyser.crawler.steam_account_client import SteamAccountClient
from achievements_analyser.crawler.steam_game_client import SteamGameClient
from achievements_analyser.crawler.steam_http import SteamApiError
from achievements_analyser.database.account_repository import AccountRepository
from achievements_analyser.database.connection import create_db_engine, create_session_factory
from achievements_analyser.database.game_repository import GameRepository
from achievements_analyser.game_import import GameImportService, ImportResult
from achievements_analyser.platform_api import AccountNotFoundError
from achievements_analyser.settings import ConfigError, DatabaseEnv, SteamEnv, load_env_file

logger = logging.getLogger(__name__)


def import_games(database: DatabaseEnv, app_ids: Sequence[int]) -> None:
    engine = create_db_engine(database.url)
    session_factory = create_session_factory(engine)
    try:
        with requests.Session() as http:
            game_client = SteamGameClient(http)
            # Always asks Steam, also for apps skipped before: an explicit import is a deliberate re-check
            for app_id in app_ids:
                try:
                    print(f"{app_id}: {_import_game(session_factory, game_client, app_id).value}")
                except SteamApiError as error:
                    print(f"{app_id}: failed ({error})")
    finally:
        engine.dispose()


def sync_account(database: DatabaseEnv, steam: SteamEnv, ref: str, name: Optional[str]) -> None:
    """Runs the steps of AccountSyncService one after another, the way a task queue would run them."""
    engine = create_db_engine(database.url)
    session_factory = create_session_factory(engine)
    try:
        with requests.Session() as http:
            game_client = SteamGameClient(http)
            account_client = SteamAccountClient(http, steam.api_key)

            with session_factory.begin() as session:
                plan = AccountSyncService(account_client, AccountRepository(session)).sync_profile(ref, name)
            if plan.games_hidden:
                print(f"Account {plan.account_id}: the profile hides its games, nothing else to do")
                return
            print(
                f"Account {plan.account_id}: {len(plan.games_to_import)} games to import, "
                f"{len(plan.games_to_update)} to update, {len(plan.games_to_link)} to link"
            )

            # A Steam error ends only its own game (each has its own transaction), the run goes on. No retries here:
            # the task queue will replace this loop and retry failed tasks itself. The next sync picks them up anyway.
            imports: Counter[ImportResult] = Counter()
            import_failures = 0
            for app_id in (*plan.games_to_import, *plan.games_to_update):
                try:
                    imports[_import_game(session_factory, game_client, app_id)] += 1
                except SteamApiError as error:
                    logger.warning("Game %s: import failed: %s", app_id, error)
                    import_failures += 1

            results: Counter[LinkResult] = Counter()
            link_failures = 0
            for link in plan.games_to_link:
                try:
                    result = _link_game(session_factory, account_client, plan.account_id, link.app_id, link.playtime_minutes)
                    if result is LinkResult.SCHEMA_OUTDATED:
                        # What the task queue would do: refresh the game, then link again
                        _import_game(session_factory, game_client, link.app_id)
                        result = _link_game(session_factory, account_client, plan.account_id, link.app_id, link.playtime_minutes)
                except SteamApiError as error:
                    logger.warning("Game %s: link failed: %s", link.app_id, error)
                    link_failures += 1
                    continue
                results[result] += 1
    finally:
        engine.dispose()

    for import_result in ImportResult:
        print(f"Import {import_result.value}: {imports[import_result]}")
    print(f"Import failed: {import_failures}")
    for result in LinkResult:
        print(f"Link {result.value}: {results[result]}")
    print(f"Link failed: {link_failures}")


def _import_game(session_factory: sessionmaker[Session], game_client: SteamGameClient, app_id: int) -> ImportResult:
    # One transaction per game: a failing game does not roll back the ones before it
    with session_factory.begin() as session:
        return GameImportService(game_client, GameRepository(session)).import_game(app_id)


def _link_game(
    session_factory: sessionmaker[Session], account_client: SteamAccountClient, account_id: int, app_id: int, playtime: int
) -> LinkResult:
    with session_factory.begin() as session:
        return AccountSyncService(account_client, AccountRepository(session)).link_game(account_id, app_id, playtime)


def _load_settings[T](read: Callable[[], T]) -> T:
    try:
        return read()
    except ConfigError as error:
        raise SystemExit(str(error)) from None


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m achievements_analyser.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    import_parser = commands.add_parser("import-game", help="add or update games with all their achievements")
    import_parser.add_argument("app_ids", nargs="+", type=int, metavar="app_id")
    account_parser = commands.add_parser("sync-account", help="add or update a Steam account with its games and achievements")
    account_parser.add_argument("ref", help="SteamID64 or Steam profile URL")
    account_parser.add_argument("--name", help="own name for the account, needed when it is added")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO)
    load_env_file()
    database = _load_settings(DatabaseEnv.from_env)
    if args.command == "import-game":
        import_games(database, args.app_ids)
    elif args.command == "sync-account":
        # Only sync-account talks to the keyed Steam API; import-game works without a key
        steam = _load_settings(SteamEnv.from_env)
        try:
            sync_account(database, steam, args.ref, args.name)
        except (ValueError, AccountNotFoundError) as error:
            raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
