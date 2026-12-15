"""The maximum length of passwords (LengthMessagePasswordUtil), as Flask-Security uses it for every new password."""

from typing import Optional

import pytest
from flask import Flask
from flask_security import Security

from achievements_analyser.web.auth.security import LengthMessagePasswordUtil


def _messages(app: Flask, password: str) -> list[str]:
    security: Security = app.extensions["security"]
    with app.app_context():
        messages: Optional[list[str]]
        messages, _normalized = security.password_util.validate(password, is_register=True, username="alice")
        return messages or []


@pytest.mark.parametrize("password", ["a" * 129, "Ö" * 65, "½" * 43])
def test_over_128_characters_after_normalizing_is_too_long(offline_app: Flask, password: str) -> None:
    # NFKD makes Ö two characters and ½ three
    assert _messages(offline_app, password) == [LengthMessagePasswordUtil.TOO_LONG]


@pytest.mark.parametrize("password", ["a" * 128, "Ö" * 64])
def test_128_characters_are_not_too_long(offline_app: Flask, password: str) -> None:
    assert LengthMessagePasswordUtil.TOO_LONG not in _messages(offline_app, password)


def test_the_other_rules_still_apply(offline_app: Flask) -> None:
    assert any("at least 15" in message for message in _messages(offline_app, "a" * 14))
