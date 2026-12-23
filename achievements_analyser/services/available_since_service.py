"""Entering since when achievements are available.

Rules:
- An achievement belongs to at most one update of its game; entering it again moves it.
- Updates of a game with the same date, name and source are one update.
- An update without achievements is deleted.
"""

import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from typing import Final, Optional, Protocol

from achievements_analyser.core.available_since_dto import UpdateValues


class UnknownGameError(LookupError):
    """The game is not in the database."""


class UnknownUpdateError(LookupError):
    """The game has no update with this id."""


class UnknownAchievementsError(LookupError):
    """The game does not have one of the achievements, or it is archived."""


class InvalidUpdateNameError(ValueError):
    """Too long, or with characters that cannot be stored."""


class InvalidUpdateSourceError(ValueError):
    """Too long, or with characters that cannot be stored."""


class InvalidAssignmentError(ValueError):
    """Nothing to do, an update without achievements, or an achievement named more than once."""


@dataclass(slots=True, frozen=True)
class UpdateEntry:
    """An update with the achievements it added."""

    values: UpdateValues
    api_names: tuple[str, ...]


class AvailableSinceStore(Protocol):
    """What AvailableSinceService needs from the database. AvailableSinceRepository is the implementation."""

    def lock_game(self, app_id: int) -> bool:
        """Let nobody else change the game's updates until the transaction ends. False if there is no such game."""
        ...

    def known_achievements(self, app_id: int, api_names: Collection[str]) -> frozenset[str]:
        """Those of `api_names` the game has and that are not archived."""
        ...

    def find_update(self, app_id: int, values: UpdateValues) -> Optional[int]: ...

    def has_update(self, app_id: int, update_id: int) -> bool: ...

    def add_update(self, app_id: int, values: UpdateValues, entered_by: int) -> int: ...

    def change_update(self, update_id: int, values: UpdateValues, entered_by: int) -> None: ...

    def assign(self, app_id: int, update_id: int, api_names: Collection[str]) -> None:
        """The achievements belong to this update now, whatever they belonged to before."""
        ...

    def move_achievements(self, app_id: int, from_update: int, to_update: int) -> None: ...

    def unassign(self, app_id: int, api_names: Collection[str]) -> None: ...

    def delete_update(self, update_id: int) -> None:
        """Its achievements have no entered date any more."""
        ...

    def delete_empty_updates(self, app_id: int) -> None: ...


class AvailableSinceService:
    MAX_NAME_LENGTH: Final = 60
    MAX_SOURCE_LENGTH: Final = 500

    def __init__(self, store: AvailableSinceStore) -> None:
        self._store = store

    def enter(self, web_user_id: int, app_id: int, entries: Sequence[UpdateEntry], removed: Collection[str]) -> None:
        """Assign achievements to updates, new or known, and take the `removed` ones out of theirs. All or nothing.

        Raises InvalidAssignmentError, InvalidUpdateNameError, InvalidUpdateSourceError, UnknownGameError and
        UnknownAchievementsError.
        """
        checked = [replace(entry, values=self._checked(entry.values)) for entry in entries]
        named = [*removed, *(api_name for entry in checked for api_name in entry.api_names)]
        wanted = frozenset(named)
        if not named or len(wanted) < len(named) or not all(entry.api_names for entry in checked):
            raise InvalidAssignmentError
        self._lock(app_id)
        unknown = wanted - self._store.known_achievements(app_id, wanted)
        if unknown:
            raise UnknownAchievementsError(sorted(unknown))

        for entry in checked:
            update_id = self._store.find_update(app_id, entry.values)
            if update_id is None:
                update_id = self._store.add_update(app_id, entry.values, web_user_id)
            self._store.assign(app_id, update_id, entry.api_names)
        if removed:
            self._store.unassign(app_id, removed)
        self._store.delete_empty_updates(app_id)

    def change(self, web_user_id: int, app_id: int, update_id: int, values: UpdateValues) -> None:
        """Change an update for all its achievements. If another one has the same values, the two become one.

        Raises InvalidUpdateNameError, InvalidUpdateSourceError, UnknownGameError and UnknownUpdateError.
        """
        checked = self._checked(values)
        self._lock_update(app_id, update_id)
        same = self._store.find_update(app_id, checked)
        if same is None:
            self._store.change_update(update_id, checked, web_user_id)
        elif same != update_id:
            self._store.move_achievements(app_id, from_update=update_id, to_update=same)
            self._store.delete_update(update_id)

    def delete(self, app_id: int, update_id: int) -> None:
        """Raises UnknownGameError and UnknownUpdateError."""
        self._lock_update(app_id, update_id)
        self._store.delete_update(update_id)

    def _lock(self, app_id: int) -> None:
        if not self._store.lock_game(app_id):
            raise UnknownGameError(app_id)

    def _lock_update(self, app_id: int, update_id: int) -> None:
        self._lock(app_id)
        if not self._store.has_update(app_id, update_id):
            raise UnknownUpdateError(update_id)

    def _checked(self, values: UpdateValues) -> UpdateValues:
        name, source = self._stripped(values.name), self._stripped(values.source)
        if not self._can_be_stored(name, self.MAX_NAME_LENGTH):
            raise InvalidUpdateNameError
        if not self._can_be_stored(source, self.MAX_SOURCE_LENGTH):
            raise InvalidUpdateSourceError
        return replace(values, name=name, source=source)

    @staticmethod
    def _stripped(text: Optional[str]) -> Optional[str]:
        return (text or "").strip() or None

    @staticmethod
    def _can_be_stored(text: Optional[str], max_length: int) -> bool:
        # PostgreSQL cannot store NUL characters and lone surrogates, and no other control character belongs in a line of text
        return text is None or (len(text) <= max_length and not any(unicodedata.category(char) in ("Cc", "Cs") for char in text))
