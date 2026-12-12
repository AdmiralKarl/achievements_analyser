"""The rule for usernames (LatinUsernameUtil), as Flask-Security uses it for the login and every new name."""

from typing import Optional

import pytest
from flask import Flask
from flask_security import Security

from achievements_analyser.web.security import LatinUsernameUtil


def _validate(app: Flask, username: str) -> tuple[Optional[str], Optional[str]]:
    security: Security = app.extensions["security"]
    with app.app_context():
        return security.username_util.validate(username)


def test_the_app_uses_the_rule(offline_app: Flask) -> None:
    security: Security = offline_app.extensions["security"]

    assert isinstance(security.username_util, LatinUsernameUtil)


@pytest.mark.parametrize(
    ("username", "stored"),
    [
        ("alice", "alice"),
        ("Jörg", "Jörg"),
        ("Ærøskøbing", "Ærøskøbing"),
        ("Łukasz.Żółw", "Łukasz.Żółw"),
        ("Ștefan_Țepeș", "Ștefan_Țepeș"),
        ("Nguyễn-Văn", "Nguyễn-Văn"),
        ("mona_2", "mona_2"),
        ("a.b-c_d", "a.b-c_d"),
        ("1234", "1234"),
        ("  bob1 ", "bob1"),
        ("a" * 32, "a" * 32),
        # NFKC: fullwidth letters become the plain ones
        ("\uff21\uff44\uff4d\uff49\uff4e", "Admin"),
        # Decomposed u + combining diaeresis becomes the one letter ü
        ("Ju\u0308rgen", "J\u00fcrgen"),
    ],
)
def test_valid_names_are_stored_normalized(offline_app: Flask, username: str, stored: str) -> None:
    assert _validate(offline_app, username) == (None, stored)


@pytest.mark.parametrize(
    "username",
    [
        "with space",
        "_alice",
        "alice.",
        "-bob-",
        "李小龍四",
        "Дмитрий",
        "émoji🙂",
        "al@ce",
        "a<b>c",
        "\u01c0bob",  # Latin letter dental click, looks like |
        "1\u01bb34",  # Latin letter two with stroke
        "alice\u0661",  # Arabic-Indic digit one
    ],
)
def test_other_characters_are_refused(offline_app: Flask, username: str) -> None:
    message, stored = _validate(offline_app, username)

    assert message is not None
    assert "Latin letters" in message
    assert stored is None


@pytest.mark.parametrize("username", ["abc", "a" * 33, "_ab"])
def test_the_length_is_checked_first(offline_app: Flask, username: str) -> None:
    message, _stored = _validate(offline_app, username)

    assert message is not None
    assert "4" in message
    assert "32" in message


def test_empty_input_gives_nothing(offline_app: Flask) -> None:
    assert _validate(offline_app, "   ") == (None, None)


def test_the_login_only_normalizes(offline_app: Flask) -> None:
    security: Security = offline_app.extensions["security"]
    with offline_app.app_context():
        # A name from before the rule still finds its user
        assert security.username_util.normalize(" 李小龍 ") == "李小龍"
        assert security.username_util.normalize("\uff21dmin") == "Admin"
