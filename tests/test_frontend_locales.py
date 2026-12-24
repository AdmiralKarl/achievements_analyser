"""The frontend's language files (frontend/src/locales/<language>.json) stay in sync with the Language enum."""

import json
from collections import Counter
from pathlib import Path
from typing import Any, Final

import pytest

from achievements_analyser.core.game_enums import AppType, Language
from achievements_analyser.web.errors import ErrorCode

LOCALES_DIR: Final = Path(__file__).resolve().parents[1] / "frontend" / "src" / "locales"


def _keys(messages: dict[str, Any], prefix: str = "") -> set[str]:
    """All message keys in dotted form, e.g. "home.title"."""
    keys: set[str] = set()
    for name, value in messages.items():
        key = f"{prefix}{name}"
        keys |= _keys(value, f"{key}.") if isinstance(value, dict) else {key}
    return keys


def _without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """JSON allows a key twice, and the second one would silently replace the first."""
    counts = Counter(name for name, _ in pairs)
    duplicates = [name for name, count in counts.items() if count > 1]
    if duplicates:
        raise ValueError(f"duplicate keys {duplicates} next to {list(counts)}")
    return dict(pairs)


def _load(language: str) -> dict[str, Any]:
    text = (LOCALES_DIR / f"{language}.json").read_text(encoding="utf-8")
    return json.loads(text, object_pairs_hook=_without_duplicates)


def test_there_is_one_language_file_per_language():
    assert {path.stem for path in LOCALES_DIR.glob("*.json")} == {language.value for language in Language}


def test_no_language_file_has_a_key_twice():
    for language in Language:
        _load(language)


def test_a_key_that_occurs_twice_is_found():
    with pytest.raises(ValueError, match="title"):
        json.loads('{"home": {"title": "a", "text": "b", "title": "c"}}', object_pairs_hook=_without_duplicates)


def test_every_language_file_has_the_same_keys():
    english = _keys(_load(Language.ENGLISH))

    for language in Language:
        keys = _keys(_load(language))
        assert keys == english, f"{language}.json: missing {sorted(english - keys)}, extra {sorted(keys - english)}"


def test_every_api_error_code_has_a_text():
    """The frontend shows errors.<code> for every error the API answers with (docs/conventions.md §12)."""
    keys = _keys(_load(Language.ENGLISH))  # the other files have the same keys, see above

    assert {f"errors.{code}" for code in ErrorCode} <= keys


def test_every_app_type_has_a_text():
    """The games page lists the games by app type (AppType in core/game_enums.py)."""
    assert {f"appType.{app_type}" for app_type in AppType} <= _keys(_load(Language.ENGLISH))


def test_every_language_has_its_own_locale_code():
    """The code (e.g. "de") is how the frontend tells the languages apart."""
    codes = [_load(language)["language"]["code"] for language in Language]
    assert len(set(codes)) == len(codes)


def test_no_message_is_empty():
    for language in Language:
        stack: list[Any] = [_load(language)]
        while stack:
            for value in stack.pop().values():
                if isinstance(value, dict):
                    stack.append(value)
                else:
                    assert isinstance(value, str), f"{language}.json has a message that is not a text"
                    assert value.strip(), f"{language}.json has an empty message"
