"""Command line entry point and composition root (CONVENTIONS.md §2).

    python -m achievements_analyser.cli import-game <app_id> [<app_id> ...]
"""

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Final, Optional

import requests
from dotenv import load_dotenv

from achievements_analyser.crawler.steam_api_client import (
    SteamApiClient,
    StoreItemUnavailableError,
    UnknownAppError,
    UnsupportedAppTypeError,
)
from achievements_analyser.database.connection import create_db_engine, create_session_factory
from achievements_analyser.database.game_repository import GameRepository
from achievements_analyser.game_import import GameImportService

# .env next to compose.yaml, i.e. the repository root
ENV_FILE: Final = Path(__file__).resolve().parents[1] / ".env"


def import_games(app_ids: Sequence[int]) -> None:
    engine = create_db_engine()
    session_factory = create_session_factory(engine)
    try:
        with requests.Session() as http:
            steam = SteamApiClient(http)
            for app_id in app_ids:
                # One transaction per game: a failing game does not roll back the ones before it
                try:
                    with session_factory.begin() as session:
                        GameImportService(steam, GameRepository(session)).import_game(app_id)
                except UnknownAppError:
                    print(f"{app_id}: unknown app, skipped")
                    continue
                except StoreItemUnavailableError:
                    print(f"{app_id}: no visible entry in the Steam store, skipped")
                    continue
                except UnsupportedAppTypeError as error:
                    print(f"{app_id}: {error}, skipped")
                    continue
                print(f"{app_id}: imported")
    finally:
        engine.dispose()


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m achievements_analyser.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    import_parser = commands.add_parser("import-game", help="add or update games with all their achievements")
    import_parser.add_argument("app_ids", nargs="+", type=int, metavar="app_id")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO)
    # Variables already set in the shell win over .env, same as with docker compose
    load_dotenv(ENV_FILE)
    if args.command == "import-game":
        import_games(args.app_ids)


if __name__ == "__main__":
    main()
