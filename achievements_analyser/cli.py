"""Command line entry point and composition root (CONVENTIONS.md §2).

    python -m achievements_analyser.cli import-game <app_id> [<app_id> ...]
    python -m achievements_analyser.cli sync-account <SteamID64 | profile URL> [--name NAME]
"""

import argparse
import logging
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final, Optional

import requests
from dotenv import load_dotenv
from sqlalchemy.orm import Session, sessionmaker

from achievements_analyser.account_sync import AccountSyncService, LinkResult
from achievements_analyser.crawler.steam_account_client import AccountNotFoundError, SteamAccountClient
from achievements_analyser.crawler.steam_game_client import (
    SteamGameClient,
    StoreItemUnavailableError,
    UnknownAppError,
    UnsupportedAppTypeError,
)
from achievements_analyser.database.account_repository import AccountRepository
from achievements_analyser.database.connection import create_db_engine, create_session_factory
from achievements_analyser.database.game_repository import GameRepository
from achievements_analyser.game_import import GameImportService
from achievements_analyser.settings import ConfigError, DatabaseSettings, SteamSettings

# .env next to compose.yaml, i.e. the repository root
ENV_FILE: Final = Path(__file__).resolve().parents[1] / ".env"


# Errors after which importing a game again makes no sense; a task queue would not retry them
FINAL_GAME_ERRORS: Final = (UnknownAppError, StoreItemUnavailableError, UnsupportedAppTypeError)


def import_games(database: DatabaseSettings, app_ids: Sequence[int]) -> None:
    engine = create_db_engine(database.url)
    session_factory = create_session_factory(engine)
    try:
        with requests.Session() as http:
            game_client = SteamGameClient(http)
            for app_id in app_ids:
                try:
                    _import_game(session_factory, game_client, app_id)
                except FINAL_GAME_ERRORS as error:
                    print(f"{app_id}: {error}, skipped")
                    continue
                print(f"{app_id}: imported")
    finally:
        engine.dispose()


def sync_account(database: DatabaseSettings, steam: SteamSettings, ref: str, name: Optional[str]) -> None:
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

            skipped = 0
            for app_id in (*plan.games_to_import, *plan.games_to_update):
                try:
                    _import_game(session_factory, game_client, app_id)
                except FINAL_GAME_ERRORS as error:
                    logging.getLogger(__name__).info("Game %s skipped: %s", app_id, error)
                    skipped += 1

            results: Counter[LinkResult] = Counter()
            for link in plan.games_to_link:
                result = _link_game(session_factory, account_client, plan.account_id, link.app_id, link.playtime_minutes)
                if result is LinkResult.SCHEMA_OUTDATED:
                    # What the task queue would do: refresh the game, then link again
                    _import_game(session_factory, game_client, link.app_id)
                    result = _link_game(session_factory, account_client, plan.account_id, link.app_id, link.playtime_minutes)
                results[result] += 1
    finally:
        engine.dispose()

    print(f"Games skipped by the import: {skipped}")
    for result in LinkResult:
        print(f"Link {result.value}: {results[result]}")


def _import_game(session_factory: sessionmaker[Session], game_client: SteamGameClient, app_id: int) -> None:
    # One transaction per game: a failing game does not roll back the ones before it
    with session_factory.begin() as session:
        GameImportService(game_client, GameRepository(session)).import_game(app_id)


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
    # Variables already set in the shell win over .env, same as with docker compose
    load_dotenv(ENV_FILE)
    database = _load_settings(DatabaseSettings.from_env)
    if args.command == "import-game":
        import_games(database, args.app_ids)
    elif args.command == "sync-account":
        # Only sync-account talks to the keyed Steam API; import-game works without a key
        steam = _load_settings(SteamSettings.from_env)
        try:
            sync_account(database, steam, args.ref, args.name)
        except (ValueError, AccountNotFoundError) as error:
            raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
