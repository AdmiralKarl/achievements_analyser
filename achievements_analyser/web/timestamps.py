"""Points in time in the API's answers (CONVENTIONS.md §12)."""

from datetime import UTC, datetime
from typing import Optional


def utc_iso(moment: Optional[datetime]) -> Optional[str]:
    """ISO 8601 in UTC. The driver returns the time in the session's time zone, not always UTC; Flask's jsonify would
    send a datetime as an HTTP date instead."""
    return None if moment is None else moment.astimezone(UTC).isoformat()
