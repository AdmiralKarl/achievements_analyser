"""Base class of the API's answers (docs/conventions.md §12)."""

from datetime import datetime, timedelta
from typing import Any

import msgspec


class NotUtcError(ValueError):
    """A point in time in an answer is not in UTC."""


class ApiDto(msgspec.Struct, frozen=True):
    """An answer of the API, or a part of one: its fields are the JSON object."""

    def __post_init__(self) -> None:
        # msgspec writes UTC as "Z", but keeps any other offset instead of converting it
        for name in self.__struct_fields__:
            value = getattr(self, name)
            for item in value.values() if isinstance(value, dict) else value if isinstance(value, list) else (value,):
                if isinstance(item, datetime) and item.utcoffset() != timedelta(0):
                    raise NotUtcError(f"{type(self).__name__}.{name} is not in UTC: {item.isoformat()}")

    def to_json(self) -> dict[str, Any]:
        """Builtins that Flask sends as JSON."""
        return msgspec.to_builtins(self)
