"""The agent's service: the backend asks it to start a dispatch or an evaluation, and
tells it when a handler has signed off a claim. One run goes at a time."""

import logging
import threading
import time
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated, Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent.dispatcher import Dispatcher
from agent.harness.locks import Locks
from agent.undercover.backend import Backend
from agent.undercover.checkpoints import claim_checkpoints
from agent.undercover.claim_agent import ClaimAgent

# The most claim agents that may work at once.
MAX_AGENTS = 25
# How long to wait before asking again whether the backend is up.
BACKEND_WAIT = 1.0

logger = logging.getLogger("uvicorn.error")
claim_locks = Locks()
run_lock = threading.Lock()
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


def run_one(work: Callable[[Dispatcher], object]) -> None:
    """Do one run's work with a dispatcher, then let the next run start."""
    try:
        with open_dispatcher() as dispatcher:
            work(dispatcher)
    finally:
        run_lock.release()


def stop_old_runs() -> None:
    """Mark any run an earlier service left running as stopped.

    The backend starts at the same time, so wait for it to answer. No run starts
    until this is done, so a new one can't be marked stopped by mistake.
    """
    try:
        with Backend.connect() as backend:
            while not backend.is_up():
                time.sleep(BACKEND_WAIT)
            backend.stop_running_runs()
    finally:
        ready.set()
        run_lock.release()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    run_lock.acquire()
    ready.clear()
    threading.Thread(target=stop_old_runs, daemon=True).start()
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


def take_run_lock() -> None:
    """Claim the one place for a run, or refuse with a 409 that says why."""
    if not ready.is_set():
        raise HTTPException(409, "The agent's service is still starting. Try again.")
    if not run_lock.acquire(blocking=False):
        raise HTTPException(409, "A dispatch or an evaluation is already running.")


@app.post("/api/dispatches", operation_id="start_dispatch", status_code=202)
def start_dispatch(
    settings: DispatchSettings, tasks: BackgroundTasks
) -> DispatchSettings:
    """Start a dispatch of the queue, once the answer is sent."""
    take_run_lock()
    tasks.add_task(run_one, lambda dispatcher: dispatcher.dispatch(settings.agents))
    return settings


@app.post("/api/evaluations", operation_id="start_evaluation", status_code=202)
def start_evaluation(
    settings: EvaluationSettings, tasks: BackgroundTasks
) -> EvaluationSettings:
    """Start an evaluation of a labelled set, once the answer is sent."""
    take_run_lock()
    tasks.add_task(
        run_one,
        lambda dispatcher: dispatcher.evaluate(
            settings.set_name, settings.tiny, settings.agents
        ),
    )
    return settings
