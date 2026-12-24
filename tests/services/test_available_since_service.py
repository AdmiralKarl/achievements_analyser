"""AvailableSinceService with a fake database (no Docker needed)."""

from collections.abc import Collection
from datetime import date
from typing import Final, Optional

import pytest

from achievements_analyser.core.available_since_dto import UpdateValues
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

APP: Final = 620
UNKNOWN: Final = 99
ALICE, BOB = 1, 2


def _values(name: Optional[str] = "1.8", day: int = 27, source: Optional[str] = None) -> UpdateValues:
    return UpdateValues(available_since=date(2014, 10, day), name=name, source=source)


class FakeStore:
    """One game APP with the achievements "a" to "e"."""

    def __init__(self) -> None:
        self.updates: dict[int, tuple[UpdateValues, int]] = {}  # id → values, who entered them
        self.assigned: dict[str, int] = {}
        self.locked = False
        self._next_id = 1

    def state(self) -> dict[Optional[str], str]:
        """Name of the update → its achievements in one text."""
        return {
            values.name: "".join(sorted(name for name, assigned in self.assigned.items() if assigned == update_id))
            for update_id, (values, _) in self.updates.items()
        }

    def id_of(self, name: str) -> int:
        return next(update_id for update_id, (values, _) in self.updates.items() if values.name == name)

    def lock_game(self, app_id: int) -> bool:
        self.locked = app_id == APP
        return self.locked

    def known_achievements(self, app_id: int, api_names: Collection[str]) -> frozenset[str]:
        return frozenset(api_names) & frozenset("abcde")

    def find_update(self, app_id: int, values: UpdateValues) -> Optional[int]:
        return next((update_id for update_id, (stored, _) in self.updates.items() if stored == values), None)

    def has_update(self, app_id: int, update_id: int) -> bool:
        return update_id in self.updates

    def add_update(self, app_id: int, values: UpdateValues, entered_by: int) -> int:
        assert self.locked
        update_id = self._next_id
        self._next_id += 1
        self.updates[update_id] = (values, entered_by)
        return update_id

    def change_update(self, update_id: int, values: UpdateValues, entered_by: int) -> None:
        assert self.locked
        self.updates[update_id] = (values, entered_by)

    def assign(self, app_id: int, update_id: int, api_names: Collection[str]) -> None:
        self.assigned |= dict.fromkeys(api_names, update_id)

    def move_achievements(self, app_id: int, from_update: int, to_update: int) -> None:
        self.assigned = {name: to_update if update_id == from_update else update_id for name, update_id in self.assigned.items()}

    def unassign(self, app_id: int, api_names: Collection[str]) -> None:
        self.assigned = {name: update_id for name, update_id in self.assigned.items() if name not in api_names}

    def delete_update(self, update_id: int) -> None:
        assert self.locked
        del self.updates[update_id]
        self.assigned = {name: assigned for name, assigned in self.assigned.items() if assigned != update_id}

    def delete_empty_updates(self, app_id: int) -> None:
        self.updates = {update_id: row for update_id, row in self.updates.items() if update_id in self.assigned.values()}


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
def service(store: FakeStore) -> AvailableSinceService:
    """With "1.8" (a, b) and "1.9" (c), entered by Alice."""
    service = AvailableSinceService(store)
    service.enter(ALICE, APP, [UpdateEntry(_values("1.8"), ("a", "b")), UpdateEntry(_values("1.9", day=28), ("c",))], [])
    assert store.state() == {"1.8": "ab", "1.9": "c"}
    return service


def test_the_same_values_are_the_same_update(service: AvailableSinceService, store: FakeStore) -> None:
    # Spaces around a text do not count, and an empty one is none
    service.enter(BOB, APP, [UpdateEntry(_values(" 1.8 ", source=" "), ("d",))], [])

    assert store.state() == {"1.8": "abd", "1.9": "c"}


@pytest.mark.parametrize("other", [_values("1.8", day=1), _values("1.80"), _values(None), _values("1.8", source="SteamDB")])
def test_other_values_are_another_update(service: AvailableSinceService, store: FakeStore, other: UpdateValues) -> None:
    service.enter(BOB, APP, [UpdateEntry(other, ("d",))], [])

    assert len(store.updates) == 3


def test_entering_again_moves_and_an_empty_update_goes(service: AvailableSinceService, store: FakeStore) -> None:
    service.enter(BOB, APP, [UpdateEntry(_values("1.8"), ("c",))], ["a"])

    assert store.state() == {"1.8": "bc"}


@pytest.mark.parametrize(
    ("entries", "removed"),
    [
        ([], []),
        ([UpdateEntry(_values(), ())], ["a"]),
        ([UpdateEntry(_values(), ("a", "a"))], []),
        ([UpdateEntry(_values(), ("a",)), UpdateEntry(_values("1.9"), ("a",))], []),
        ([UpdateEntry(_values(), ("a",))], ["a"]),
    ],
)
def test_contradictions_are_refused(
    service: AvailableSinceService, store: FakeStore, entries: list[UpdateEntry], removed: list[str]
) -> None:
    with pytest.raises(InvalidAssignmentError):
        service.enter(BOB, APP, entries, removed)

    assert store.state() == {"1.8": "ab", "1.9": "c"}


@pytest.mark.parametrize(("api_names", "removed"), [(("d", "x"), []), (("d",), ["x"])])
def test_an_unknown_achievement_stops_everything(
    service: AvailableSinceService, store: FakeStore, api_names: tuple[str, ...], removed: list[str]
) -> None:
    with pytest.raises(UnknownAchievementsError):
        service.enter(BOB, APP, [UpdateEntry(_values("2.0"), api_names)], removed)

    assert store.state() == {"1.8": "ab", "1.9": "c"}


def test_changing_keeps_the_achievements_and_notes_who(service: AvailableSinceService, store: FakeStore) -> None:
    service.change(BOB, APP, store.id_of("1.8"), _values("1.8.1", source="https://example.org"))

    assert store.state() == {"1.8.1": "ab", "1.9": "c"}
    assert store.updates[store.id_of("1.8.1")] == (_values("1.8.1", source="https://example.org"), BOB)


def test_changing_nothing_leaves_who_entered_it(service: AvailableSinceService, store: FakeStore) -> None:
    service.change(BOB, APP, store.id_of("1.8"), _values("1.8"))

    assert store.updates[store.id_of("1.8")] == (_values("1.8"), ALICE)


def test_changing_to_the_values_of_another_makes_them_one(service: AvailableSinceService, store: FakeStore) -> None:
    service.change(BOB, APP, store.id_of("1.8"), _values("1.9", day=28))

    assert store.state() == {"1.9": "abc"}


def test_deleting_an_update(service: AvailableSinceService, store: FakeStore) -> None:
    service.delete(APP, store.id_of("1.8"))

    assert store.state() == {"1.9": "c"}


def test_unknown_games_and_updates(service: AvailableSinceService) -> None:
    with pytest.raises(UnknownGameError):
        service.enter(ALICE, UNKNOWN, [], ["a"])
    with pytest.raises(UnknownGameError):
        service.change(ALICE, UNKNOWN, 1, _values())
    with pytest.raises(UnknownUpdateError):
        service.change(ALICE, APP, UNKNOWN, _values())
    with pytest.raises(UnknownUpdateError):
        service.delete(APP, UNKNOWN)


@pytest.mark.parametrize("text", ["a\x00b", "a\nb", "a\ud800b", "x" * 501])
def test_texts_that_are_too_long_or_cannot_be_stored(service: AvailableSinceService, text: str) -> None:
    with pytest.raises(InvalidUpdateNameError):
        service.enter(ALICE, APP, [UpdateEntry(_values(text), ("d",))], [])
    with pytest.raises(InvalidUpdateSourceError):
        service.change(ALICE, APP, 1, _values(source=text))
