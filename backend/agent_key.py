"""The agent's key: whether a request carries it."""

import os
import secrets

HEADER = "X-API-Key"
VARIABLE = "UNDERCOVER_API_KEY"


def is_agents_key(sent: str | None) -> bool:
    """True if what a request sent is the agent's key. An unset key matches nothing."""
    key = os.getenv(VARIABLE, "")
    if not key or sent is None:
        return False
    return secrets.compare_digest(sent.encode(), key.encode())
