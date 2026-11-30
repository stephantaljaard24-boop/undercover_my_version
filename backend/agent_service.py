"""Asking the agent's service to start a run, to work a round of improvement or to
carry on a signed-off claim."""

import logging
import os

import httpx
from fastapi import HTTPException

DEFAULT_AGENT = "http://127.0.0.1:8002"
TIMEOUT = 5
# The refusals the service passes back, which the dashboard shows.
REFUSALS = {httpx.codes.NOT_FOUND, httpx.codes.CONFLICT}

logger = logging.getLogger(__name__)


def address() -> str:
    return os.getenv("UNDERCOVER_AGENT") or DEFAULT_AGENT


def ask(path: str, body: dict[str, object]) -> httpx.Response:
    """Ask the agent's service to do something.

    Raise its refusal with its reason, or a 503 if it can't be reached.
    """
    try:
        response = httpx.post(f"{address()}{path}", json=body, timeout=TIMEOUT)
    except httpx.HTTPError:
        raise HTTPException(503, "The agent's service isn't running.") from None
    if response.status_code in REFUSALS:
        raise HTTPException(response.status_code, response.json()["detail"])
    response.raise_for_status()
    return response


def start_dispatch(agents: int) -> None:
    """Ask the agent's service to start a dispatch."""
    ask("/api/dispatches", {"agents": agents})


def start_evaluation(set_name: str, tiny: bool, agents: int) -> None:
    """Ask the agent's service to start an evaluation of a set."""
    ask("/api/evaluations", {"set_name": set_name, "tiny": tiny, "agents": agents})


def start_round(handler: str) -> str:
    """Ask the agent's service to start a round, and return the round's id."""
    return ask("/api/rounds", {"handler": handler}).json()["round_id"]


def approve(round_id: str, number: int, handler: str) -> None:
    path = f"/api/rounds/{round_id}/proposals/{number}/approve"
    ask(path, {"handler": handler})


def reject(round_id: str, number: int, handler: str, reason: str) -> None:
    path = f"/api/rounds/{round_id}/proposals/{number}/reject"
    ask(path, {"handler": handler, "reason": reason})


def tell(path: str, about: str) -> None:
    """Tell the agent's service of something already saved. An agent that can't be
    reached is only logged."""
    try:
        httpx.post(f"{address()}{path}", timeout=TIMEOUT)
    except httpx.HTTPError as error:
        logger.warning("Could not tell the agent about %s: %s", about, error)


def notify_signed_off(claim_id: str) -> None:
    """Ask the agent's service to carry on with a signed-off claim."""
    tell(f"/api/claims/{claim_id}/resume", claim_id)


def stop_round(round_id: str) -> None:
    """Ask the agent's service to start no more work for a stopped round."""
    tell(f"/api/rounds/{round_id}/stop", round_id)
