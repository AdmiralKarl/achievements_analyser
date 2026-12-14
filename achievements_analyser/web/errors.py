"""Machine-readable error codes of the API (CONVENTIONS.md §12).

Every error answer carries one of them, so the frontend can show a translated text (errors.<code> in
frontend/src/locales/).
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Optional


class ErrorCode(StrEnum):
    # One per HTTP status we answer with; used when nothing more specific is known
    BAD_REQUEST = "bad_request"
    UNAUTHORIZED = "unauthorized"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    INTERNAL_ERROR = "internal_error"
    # Specific errors
    INVALID_PARAMETER = "invalid_parameter"
    NAME_TAKEN = "name_taken"
    # 409 in the queue area: the account is in the database already (details: account_id, name)
    ACCOUNT_KNOWN = "account_known"
    # 409 in the queue area: a sync of the account waits or runs already
    SYNC_ACTIVE = "sync_active"
    # 409 in the queue area: the sync has ended already, there is nothing to cancel
    SYNC_ENDED = "sync_ended"
    # 503: the task queue (Redis) is not reachable, the task was not sent
    QUEUE_UNREACHABLE = "queue_unreachable"
    # 403: the password must be entered again first (POST /api/auth/verify), see web/auth/security.py
    REAUTH_REQUIRED = "reauth_required"
    # 429: too many wrong passwords, the account is locked for a while (web/auth/login_lockout.py)
    TOO_MANY_ATTEMPTS = "too_many_attempts"


# For errors raised by Flask itself (e.g. the routing 404). Other 4xx count as bad_request, other 5xx as internal_error.
STATUS_CODES: Final[Mapping[int, ErrorCode]] = MappingProxyType({
    400: ErrorCode.BAD_REQUEST,
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    500: ErrorCode.INTERNAL_ERROR,
})


def code_for_status(status: int) -> ErrorCode:
    return STATUS_CODES.get(status, ErrorCode.INTERNAL_ERROR if status >= 500 else ErrorCode.BAD_REQUEST)


class ApiError(Exception):
    """Raised by a view for an expected error; web/auth/access.py turns it into the error answer.

    `details` goes to the client as it is: only harmless facts such as {"parameter": "lang"}, never internals.
    """

    def __init__(self, status: int, code: ErrorCode, details: Optional[Mapping[str, str]] = None) -> None:
        super().__init__(f"{status} {code}")
        self.status = status
        self.code = code
        self.details: Mapping[str, str] = details or {}
