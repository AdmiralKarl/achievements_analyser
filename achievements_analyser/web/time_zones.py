"""The time zones a request may name, and the old names that Chrome still reports although the zones were renamed long ago.

PostgreSQL (the postgres:19 image) only knows the current names and fails on the old ones, while Python usually knows
both. Found by comparing Intl.supportedValuesOf('timeZone') with the zone.tab of the time zone database (2026-12-02);
all other names are the same on both sides. Firefox (161, checked the same way) only reports current names.
"""

from collections.abc import Callable, Mapping
from typing import Final
from zoneinfo import available_timezones

CURRENT_NAMES: Final[Mapping[str, str]] = {
    "Africa/Asmera": "Africa/Asmara",
    "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
    "America/Catamarca": "America/Argentina/Catamarca",
    "America/Coral_Harbour": "America/Atikokan",
    "America/Cordoba": "America/Argentina/Cordoba",
    "America/Godthab": "America/Nuuk",
    "America/Indianapolis": "America/Indiana/Indianapolis",
    "America/Jujuy": "America/Argentina/Jujuy",
    "America/Louisville": "America/Kentucky/Louisville",
    "America/Mendoza": "America/Argentina/Mendoza",
    "Asia/Calcutta": "Asia/Kolkata",
    "Asia/Katmandu": "Asia/Kathmandu",
    "Asia/Rangoon": "Asia/Yangon",
    "Asia/Saigon": "Asia/Ho_Chi_Minh",
    "Atlantic/Faeroe": "Atlantic/Faroe",
    "Europe/Kiev": "Europe/Kyiv",
    "Pacific/Enderbury": "Pacific/Kanton",
    "Pacific/Ponape": "Pacific/Pohnpei",
    "Pacific/Truk": "Pacific/Chuuk",
}


class TimeZones:
    """Built once per app: Python reads its list of zones only here, and the database is asked once per zone.

    Only names Python knows are remembered, so values that clients make up cannot fill the memory.
    """

    def __init__(self) -> None:
        self._python: Final = frozenset(available_timezones())
        self._in_database: set[str] = set()

    def knows(self, name: str, known_to_database: Callable[[str], bool]) -> bool:
        """Whether both lists have it: the database's lacks second names like US/Eastern, Python's keeps out
        abbreviations and formulas ("CET-1CEST") that the database would take.
        """
        if name not in self._python:
            return False
        if name in self._in_database:
            return True
        if not known_to_database(name):
            return False
        self._in_database.add(name)
        return True
