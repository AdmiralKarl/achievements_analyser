"""Entering since when the achievements of a game are available; the rules are in services/available_since_service.py."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Optional

from flask import Blueprint
from flask_security import current_user
from sqlalchemy.orm import Session

from achievements_analyser.core.available_since_dto import UpdateValues
from achievements_analyser.database.repositories.available_since_repository import AvailableSinceRepository
from achievements_analyser.services.available_since_service import (
    AvailableSinceService,
    InvalidAssignmentError,
    InvalidUpdateNameError,
    InvalidUpdateSourceError,
    UnknownAchievementsError,
    UnknownGameError,
    UnknownUpdateError,
    UpdateEntry,
)
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import MAX_ID, body_object, body_value, day_or_none, language_param
from achievements_analyser.web.paths import API_PREFIX


def admin_available_since_blueprint(session: Callable[[], Session]) -> Blueprint:
    """`session` returns the database session of the current request (the app's scoped_session)."""
    blueprint = Blueprint("admin_available_since", __name__, url_prefix=f"{API_PREFIX}/admin/queue/games/<int:app_id>")

    def service() -> AvailableSinceService:
        return AvailableSinceService(AvailableSinceRepository(session()))

    @blueprint.get("/available-since")
    def available_since(app_id: int) -> dict[str, Any]:
        language = language_param()
        game = AvailableSinceRepository(session()).game(app_id, language) if app_id <= MAX_ID else None
        if game is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        return game.to_json()

    @blueprint.post("/available-since")
    def enter(app_id: int) -> tuple[str, int]:
        entries, removed = [_entry(entry) for entry in body_value("updates", list)], _api_names(body_value("removed", list), "removed")
        with _service_errors():
            service().enter(current_user.id, _known_size(app_id), entries, removed)
        session().commit()
        return "", 204

    @blueprint.put("/updates/<int:update_id>")
    def change_update(app_id: int, update_id: int) -> tuple[str, int]:
        values = _values(body_object())
        with _service_errors():
            service().change(current_user.id, _known_size(app_id), _known_size(update_id), values)
        session().commit()
        return "", 204

    @blueprint.delete("/updates/<int:update_id>")
    def delete_update(app_id: int, update_id: int) -> tuple[str, int]:
        with _service_errors():
            service().delete(_known_size(app_id), _known_size(update_id))
        session().commit()
        return "", 204

    return blueprint


@contextmanager
def _service_errors() -> Iterator[None]:
    try:
        yield
    except (UnknownGameError, UnknownUpdateError):
        raise ApiError(404, ErrorCode.NOT_FOUND) from None
    except UnknownAchievementsError:
        raise ApiError(404, ErrorCode.NOT_FOUND, {"parameter": "achievements"}) from None
    except InvalidUpdateNameError:
        raise _invalid("name") from None
    except InvalidUpdateSourceError:
        raise _invalid("source") from None
    except InvalidAssignmentError:
        raise _invalid("updates") from None


def _invalid(parameter: str) -> ApiError:
    return ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": parameter})


def _known_size(number: int) -> int:
    # A larger id would make the query fail instead of finding nothing
    if number > MAX_ID:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return number


def _entry(entry: object) -> UpdateEntry:
    if not isinstance(entry, dict):
        raise _invalid("updates")
    return UpdateEntry(values=_values(entry), api_names=_api_names(entry.get("achievements"), "achievements"))


def _values(entry: Mapping[str, Any]) -> UpdateValues:
    day = entry.get("available_since")
    available_since = day_or_none(day) if isinstance(day, str) else None
    if available_since is None:
        raise _invalid("available_since")
    return UpdateValues(available_since=available_since, name=_optional_text(entry, "name"), source=_optional_text(entry, "source"))


def _optional_text(entry: Mapping[str, Any], name: str) -> Optional[str]:
    # Missing is an error, so a misspelled field is noticed
    text = entry.get(name, False)
    if text is not None and not isinstance(text, str):
        raise _invalid(name)
    return text


def _api_names(names: object, parameter: str) -> tuple[str, ...]:
    # PostgreSQL text can hold neither NUL nor lone surrogates; the query would fail
    if not isinstance(names, list) or not all(isinstance(name, str) and "\0" not in name and _is_unicode(name) for name in names):
        raise _invalid(parameter)
    return tuple(names)


def _is_unicode(text: str) -> bool:
    return not any("\ud800" <= char <= "\udfff" for char in text)
