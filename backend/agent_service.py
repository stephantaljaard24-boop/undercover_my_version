"""Asking the agent's service to start a run or to carry on a signed-off claim."""

import logging
import os

import httpx
from fastapi import HTTPException

DEFAULT_AGENT = "http://127.0.0.1:8002"
TIMEOUT = 5

logger = logging.getLogger(__name__)


def address() -> str:
    return os.getenv("UNDERCOVER_AGENT") or DEFAULT_AGENT


def start_dispatch(agents: int) -> None:
    """Ask the agent's service to start a dispatch."""
    start("/api/dispatches", {"agents": agents})


def start_evaluation(set_name: str, tiny: bool, agents: int) -> None:
    """Ask the agent's service to start an evaluation of a set."""
    settings = {"set_name": set_name, "tiny": tiny, "agents": agents}
    start("/api/evaluations", settings)


def start(path: str, settings: dict[str, object]) -> None:
    """Ask the agent's service to start a run.

    Raise a 409 with the service's reason if it refuses, and a 503 if it can't be
    reached.
    """
    try:
        response = httpx.post(f"{address()}{path}", json=settings, timeout=TIMEOUT)
    except httpx.HTTPError:
        raise HTTPException(503, "The agent's service isn't running.") from None
    if response.status_code == httpx.codes.CONFLICT:
        raise HTTPException(409, response.json()["detail"])
    response.raise_for_status()


def notify_signed_off(claim_id: str) -> None:
    """Ask the agent's service to carry on with a signed-off claim.

    The sign-off is already saved, so an agent that can't be reached is only logged.
    """
    try:
        httpx.post(f"{address()}/api/claims/{claim_id}/resume", timeout=TIMEOUT)
    except httpx.HTTPError as error:
        logger.warning("Could not tell the agent about %s: %s", claim_id, error)
