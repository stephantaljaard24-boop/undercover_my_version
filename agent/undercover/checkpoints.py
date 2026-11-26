"""Where the claim graph saves its progress: the undercover schema of DATABASE_URL."""

import os
from functools import cache

from agent.harness.checkpoints import PostgresCheckpoints

SCHEMA = "undercover"


@cache
def claim_checkpoints() -> PostgresCheckpoints:
    """The claim graph's checkpoints on DATABASE_URL, one pool for the process."""
    url = os.getenv("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set. The agent saves its progress there.")
    return PostgresCheckpoints(url, SCHEMA)
