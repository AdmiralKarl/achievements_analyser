"""Download real Steam answers into steam_responses/<kind>/<app_id>.json (needs internet, no API key).

Run from achievements_analyser/:
    python -m tests.crawler.refresh_steam_responses                         # refresh every saved case
    python -m tests.crawler.refresh_steam_responses refresh store 382310    # refresh one case
    python -m tests.crawler.refresh_steam_responses add achievements 1234   # save a new case

The request is built by SteamGameClient itself, exactly as in production; this script only records the raw answer.
A file with "keep": true (set by hand, reason in "keep_reason") holds a special case Steam no longer shows, e.g. a
game while it was still in early access. It is never refreshed; "downloaded_at" tells from when it is.

After a refresh run the parser tests. If one fails, either Steam changed its format (fix the client) or the game
changed, e.g. a new DLC set (update the expectations in test_steam_responses.py).
"""

import argparse
import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final, Optional

import requests

from achievements_analyser.core.game_enums import Language
from achievements_analyser.crawler.steam_game_client import SteamGameClient
from achievements_analyser.crawler.steam_http import SteamApiError
from tests.fakes import FakeRateLimiter

RESPONSES_DIR: Final = Path(__file__).parent / "steam_responses"
LANGUAGE: Final = Language.ENGLISH

type Fetch = Callable[[SteamGameClient, int, Language], object]

# Kind of saved answer → the client call that requests it
FETCHERS: Final[Mapping[str, Fetch]] = MappingProxyType({
    "achievements": SteamGameClient.fetch_game_achievements,
    "store": SteamGameClient.fetch_store_item,
})


def response_path(kind: str, app_id: int) -> Path:
    return RESPONSES_DIR / kind / f"{app_id}.json"


def saved_cases() -> list[tuple[str, int]]:
    """Every saved (kind, app_id), sorted."""
    return sorted((kind, int(path.stem)) for kind in FETCHERS for path in (RESPONSES_DIR / kind).glob("*.json"))


def load_case(kind: str, app_id: int) -> dict[str, Any]:
    return json.loads(response_path(kind, app_id).read_text(encoding="utf-8"))


def _download(session: requests.Session, kind: str, app_id: int) -> dict[str, Any]:
    recorded: list[Any] = []

    def _record(response: requests.Response, *args: Any, **kwargs: Any) -> None:
        if response.ok:
            recorded.append(response.json())

    session.hooks["response"] = [_record]
    try:
        # Few calls, started by hand: no shared rate limit needed
        FETCHERS[kind](SteamGameClient(session, FakeRateLimiter()), app_id, LANGUAGE)
    except SteamApiError as error:
        # Expected for some cases (unknown app, DLC, hidden store item): the answer is what we want to keep
        if not recorded:
            raise
        print(f"  ({type(error).__name__}: {error})")
    return recorded[-1]


def _save(session: requests.Session, kind: str, app_id: int) -> None:
    case = {
        "app_id": app_id,
        "language": LANGUAGE.value,
        "downloaded_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "response": _download(session, kind, app_id),
    }
    path = response_path(kind, app_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Indented, so a format change shows up as a readable git diff
    path.write_text(json.dumps(case, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{kind}/{app_id}: saved")


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", choices=("refresh", "add"), default="refresh")
    parser.add_argument("kind", nargs="?", choices=tuple(FETCHERS))
    parser.add_argument("app_id", nargs="?", type=int)
    args = parser.parse_args(argv)

    with requests.Session() as session:
        if args.kind is None or args.app_id is None:
            if args.command == "add":
                parser.error("add needs a kind and an app id")
            for kind, app_id in saved_cases():
                if load_case(kind, app_id).get("keep"):
                    print(f"{kind}/{app_id}: kept")
                else:
                    _save(session, kind, app_id)
            return

        exists = response_path(args.kind, args.app_id).exists()
        if args.command == "add" and exists:
            parser.error(f"{args.kind}/{args.app_id} exists already, use refresh")
        if args.command == "refresh" and not exists:
            parser.error(f"{args.kind}/{args.app_id} does not exist, use add")
        if exists and load_case(args.kind, args.app_id).get("keep"):
            parser.error(f"{args.kind}/{args.app_id} is kept on purpose; remove \"keep\" from the file first")
        _save(session, args.kind, args.app_id)


if __name__ == "__main__":
    main()
