"""The agent's service: the backend asks it to start a dispatch, an evaluation or a
round of improvement, passes it a handler's decision on a proposal, and tells it of
a sign-off or a stopped round. One stretch of work goes at a time."""

import logging
import os
import threading
import time
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated, Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException
from langgraph.checkpoint.base import BaseCheckpointSaver
from pydantic import BaseModel, Field

from agent.dispatcher import Dispatcher, RoundEvaluation
from agent.harness.locks import Locks, OneStretch
from agent.round_work import Answer, RoundWork, round_work
from agent.undercover.backend import Backend
from agent.undercover.backend_connection import KEY_VARIABLE, Refused
from agent.undercover.checkpoints import claim_checkpoints
from agent.undercover.claim_agent import ClaimAgent

# The most claim agents that may work at once.
MAX_AGENTS = 25
# How long to wait before asking again whether the backend is up.
BACKEND_WAIT = 1.0
# What a refusal calls each kind of work.
DISPATCH = "A dispatch"
EVALUATION = "An evaluation"
ROUND = "The improver"

logger = logging.getLogger("uvicorn.error")
claim_locks = Locks()
stretch = OneStretch()
# Rounds a handler has stopped, whose claim agents make no more model calls.
stopped_rounds: set[str] = set()
# Set unless the service is still putting right what an earlier one left.
ready = threading.Event()
ready.set()


class Accepted(BaseModel):
    claim_id: str


class DispatchSettings(BaseModel):
    agents: Annotated[int, Field(ge=1, le=MAX_AGENTS)]


class EvaluationSettings(DispatchSettings):
    set_name: Literal["evaluation", "held_out"]
    tiny: bool


class Handler(BaseModel):
    """Who asked for a round, or approved a proposal."""

    handler: str


class Rejection(Handler):
    reason: str


class RoundAccepted(BaseModel):
    round_id: str


@contextmanager
def open_claims() -> Iterator[ClaimAgent]:
    """The claim agent on the real backend and the real database."""
    with Backend.connect() as backend:
        yield ClaimAgent(backend, claim_checkpoints())


@contextmanager
def open_dispatcher() -> Iterator[Dispatcher]:
    """A dispatcher for one run, with the checkpoints' tables set up for it."""
    claim_checkpoints().setup()
    with open_claims() as claims:
        yield Dispatcher(claims.backend, claims.pick_up, claim_locks, logger.info)


def carry_on(claim_id: str) -> None:
    """Carry on a signed-off claim, once no other work holds it, and log the end."""
    with claim_locks.of(claim_id), open_claims() as claims:
        logger.info(claims.carry_on(claim_id, paused_only=True).line)


@contextmanager
def improver_saver() -> Iterator[BaseCheckpointSaver]:
    """A saver of the improver's own, on the process's connections."""
    checkpoints = claim_checkpoints()
    checkpoints.setup()
    with checkpoints() as saver:
        yield saver


def evaluate_in_round(test: RoundEvaluation) -> None:
    with open_dispatcher() as dispatcher:
        dispatcher.evaluate_in_round(test)


@contextmanager
def open_rounds() -> Iterator[RoundWork]:
    """The work of rounds of improvement on the real backend."""
    stopped = stopped_rounds.__contains__
    with round_work(evaluate_in_round, improver_saver, stopped) as rounds:
        yield rounds


def run_one(work: Callable[[Dispatcher], object]) -> None:
    """Do one run's work with a dispatcher, then let the next work start."""
    try:
        with open_dispatcher() as dispatcher:
            work(dispatcher)
    finally:
        stretch.release()


def run_stretch(work: Callable[[RoundWork], object]) -> None:
    """Do one stretch of a round's work, then let the next work start."""
    try:
        with open_rounds() as rounds:
            work(rounds)
    finally:
        stretch.release()


def stop_old_work() -> None:
    """Mark any run or round that an earlier service cut off as stopped.

    The backend starts at the same time, so wait for it to answer. Nothing starts
    until this is done, so new work can't be marked stopped by mistake.
    """
    try:
        with Backend.connect() as backend:
            while not backend.is_up():
                time.sleep(BACKEND_WAIT)
            backend.stop_running_runs()
        with open_rounds() as rounds:
            rounds.stop_unfinished()
    finally:
        ready.set()
        stretch.release()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not os.getenv(KEY_VARIABLE):
        raise RuntimeError(
            f"{KEY_VARIABLE} is missing: the service can't call the backend"
        )
    stretch.take("The service's start")
    ready.clear()
    threading.Thread(target=stop_old_work, daemon=True).start()
    yield


app = FastAPI(title="UnderCover Agent", lifespan=lifespan)


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the agent's service is running."""
    return {"status": "ok"}


@app.post("/api/claims/{claim_id}/resume", operation_id="resume_claim", status_code=202)
def resume_claim(claim_id: str, tasks: BackgroundTasks) -> Accepted:
    """Carry on a claim a handler has signed off, once the answer is sent."""
    tasks.add_task(carry_on, claim_id)
    return Accepted(claim_id=claim_id)


def take(what: str) -> None:
    """Claim the one place for a stretch of work, or refuse with a 409 that says
    what is running."""
    if not ready.is_set():
        raise HTTPException(409, "The agent's service is still starting. Try again.")
    if running := stretch.take(what):
        raise HTTPException(409, f"{running} is already running.")


@contextmanager
def reserved(what: str) -> Iterator[None]:
    """Take the place for a stretch of work that starts after the answer, and give
    it back if its start is refused or fails."""
    take(what)
    try:
        yield
    except Refused as refusal:
        stretch.release()
        raise HTTPException(refusal.status_code, refusal.reason) from None
    except BaseException:
        stretch.release()
        raise


@app.post("/api/dispatches", operation_id="start_dispatch", status_code=202)
def start_dispatch(
    settings: DispatchSettings, tasks: BackgroundTasks
) -> DispatchSettings:
    """Start a dispatch of the queue, once the answer is sent."""
    take(DISPATCH)
    tasks.add_task(run_one, lambda dispatcher: dispatcher.dispatch(settings.agents))
    return settings


@app.post("/api/evaluations", operation_id="start_evaluation", status_code=202)
def start_evaluation(
    settings: EvaluationSettings, tasks: BackgroundTasks
) -> EvaluationSettings:
    """Start an evaluation of a labelled set, once the answer is sent."""
    take(EVALUATION)
    tasks.add_task(
        run_one,
        lambda dispatcher: dispatcher.evaluate(
            settings.set_name, settings.tiny, settings.agents
        ),
    )
    return settings


@app.post("/api/rounds", operation_id="start_round", status_code=202)
def start_round(asked: Handler, tasks: BackgroundTasks) -> RoundAccepted:
    """Record a new round of improvement, and work it once the answer is sent."""
    with reserved(ROUND), open_rounds() as rounds:
        round_id = rounds.open(asked.handler)
    tasks.add_task(run_stretch, lambda work: work.begin(round_id))
    return RoundAccepted(round_id=round_id)


def decide(round_id: str, number: int, answer: Answer, tasks: BackgroundTasks) -> None:
    """Record a handler's decision, then carry the improver on. A refusal records
    nothing."""
    with reserved(ROUND), open_rounds() as rounds:
        rounds.record(round_id, number, answer)
    tasks.add_task(run_stretch, lambda work: work.resume(round_id, answer))


@app.post(
    "/api/rounds/{round_id}/proposals/{number}/approve",
    operation_id="approve_proposal",
    status_code=202,
)
def approve_proposal(
    round_id: str, number: int, asked: Handler, tasks: BackgroundTasks
) -> RoundAccepted:
    """Approve the proposal a round waits on."""
    decide(round_id, number, Answer(asked.handler, True, ""), tasks)
    return RoundAccepted(round_id=round_id)


@app.post(
    "/api/rounds/{round_id}/proposals/{number}/reject",
    operation_id="reject_proposal",
    status_code=202,
)
def reject_proposal(
    round_id: str, number: int, asked: Rejection, tasks: BackgroundTasks
) -> RoundAccepted:
    """Reject the proposal a round waits on, with the reason."""
    decide(round_id, number, Answer(asked.handler, False, asked.reason), tasks)
    return RoundAccepted(round_id=round_id)


@app.post("/api/rounds/{round_id}/stop", operation_id="stop_round", status_code=202)
def stop_round(round_id: str) -> RoundAccepted:
    """Start no more claims or model calls for a round that has been stopped."""
    stopped_rounds.add(round_id)
    return RoundAccepted(round_id=round_id)
