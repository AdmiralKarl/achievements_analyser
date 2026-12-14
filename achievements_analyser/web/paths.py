"""URL paths shared by the web layer."""

from typing import Final

# Everything under it needs a login (except the login itself); everything else is the frontend (web/auth/access.py)
API_PREFIX: Final = "/api"
