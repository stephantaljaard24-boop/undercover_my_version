"""A round's stretches of work: the first evaluations, the improver up to its next
pause, a new version's evaluations, and the round's end."""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from functools import partial

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command

from agent.dispatcher import RoundEvaluation
from agent.harness import tracing
from agent.harness.approvals import approve, reject, waiting_call
from agent.harness.checkpoints import Checkpoints
from agent.harness.handoff import apart
from agent.harness.model import chat_model, chosen_model
from agent.improver import MODEL, REQUEST, TIMEOUT, build_improver, ending, proposal_of
from agent.undercover.backend_connection import Refused
from agent.undercover.improver_backend import ImproverBackend
from agent.undercover.improver_records import Plan, Verdict

logger = logging.getLogger("uvicorn.error")

NOTHING_TO_EVALUATE = "There's no new version to evaluate. Propose a change first."

# Runs one evaluation of a round through the dispatcher.
Evaluate = Callable[[RoundEvaluation], object]


@dataclass(frozen=True)
class Answer:
    """A handler's decision on the proposal a round waits on."""

    handler: str
    approved: bool
    # Empty for an approval.
    reason: str


def report(verdict: Verdict, version: int) -> str:
    """What the improver is told of a verdict: the verdict and the scores only."""
    outcome = "Kept" if verdict.kept else "Rolled back"
    scores = verdict.model_dump_json(exclude={"kept", "why"}, indent=2)
    return f"{outcome} version {version}: {verdict.why}\n{scores}"


@dataclass
class RoundWork:
    """Works rounds of improvement.

    `evaluate` runs one evaluation, `checkpoints` lends the improver a saver, and
    `stopped` says whether a handler has stopped a round. With no `llm` the
    improver uses its own model.
    """

    rounds: ImproverBackend
    evaluate: Evaluate
    checkpoints: Checkpoints
    stopped: Callable[[str], bool]
    llm: BaseChatModel | None = None

    def stop_unfinished(self) -> None:
        """Stop any round that a restart cut off."""
        self.rounds.stop_unfinished()

    def open(self, handler: str) -> str:
        """Record a new round, and return its id."""
        return self.rounds.create_round(handler).round_id

    def record(self, round_id: str, number: int, answer: Answer) -> None:
        """Record a handler's decision, before the improver is told of it."""
        decision = {
            "approved": answer.approved,
            "handler": answer.handler,
            "reason": answer.reason,
        }
        self.rounds.record_proposal_decision(round_id, number, decision)

    def begin(self, round_id: str) -> None:
        """Run the evaluations the current version lacks, then the improver."""
        with self.stopping_on_failure(round_id):
            try:
                plan = self.rounds.plan(round_id, "first")
            except Refused as refusal:
                self.rounds.finish(round_id, refusal.reason)
                return
            self.evaluate_all(round_id, plan)
            if self.rounds.round_state(round_id).stopped:
                return
            self.rounds.set_improving(round_id)
            self.improve(round_id, {"messages": [HumanMessage(REQUEST)]})

    def resume(self, round_id: str, answer: Answer) -> None:
        """Carry the improver on from the proposal a handler has decided."""
        command = approve() if answer.approved else reject(answer.reason)
        with self.stopping_on_failure(round_id):
            self.improve(round_id, command)

    def improve(self, round_id: str, graph_input: dict | Command) -> None:
        """Run the improver until it asks a handler something, or ends the round."""
        llm = self.llm or chat_model(chosen_model(MODEL), timeout=TIMEOUT)
        config = tracing.settings(round_id, [round_id])
        config["configurable"] = {"thread_id": round_id}
        with self.checkpoints() as saver:
            evaluate = partial(self.evaluate_version, round_id)
            improver = build_improver(llm, self.rounds, round_id, evaluate, saver)
            try:
                result = improver.invoke(
                    graph_input, RunnableConfig(**config), durability="sync"
                )
            finally:
                tracing.flush()
        state = self.rounds.round_state(round_id)
        if state.stopped:
            return
        waiting = waiting_call(result)
        proposed = proposal_of(waiting) if waiting else None
        if proposed:
            self.rounds.propose(round_id, proposed)
        else:
            self.rounds.finish(round_id, ending(result, state))

    def evaluate_all(self, round_id: str, plan: Plan) -> None:
        """Run the evaluations planned, until the round is stopped or spent."""
        for set_name in plan.sets:
            state = self.rounds.round_state(round_id)
            if state.stopped or state.spent_out or self.stopped(round_id):
                return
            test = RoundEvaluation(
                round_id,
                plan.configuration,
                set_name,
                state.agents,
                partial(self.stopped, round_id),
            )
            # Apart, so the claim agents are no part of the improver's graph.
            apart(partial(self.evaluate, test))

    def evaluate_version(self, round_id: str) -> str:
        """Evaluate the new version three times, and keep it or roll it back."""
        state = self.rounds.round_state(round_id)
        if state.tried_version is None or state.judged:
            return NOTHING_TO_EVALUATE
        self.evaluate_all(round_id, self.rounds.plan(round_id, "version"))
        return report(self.rounds.verdict(round_id), state.tried_version)

    @contextmanager
    def stopping_on_failure(self, round_id: str) -> Iterator[None]:
        """Stop the round with the reason if its work fails."""
        try:
            yield
        except Exception as error:
            reason = f"The round's work failed: {type(error).__name__}: {error}"
            logger.warning("%s: %s", round_id, reason)
            # A round that is already stopped records nothing more.
            with suppress(Refused):
                self.rounds.stop(round_id, reason)
            raise


@contextmanager
def round_work(
    evaluate: Evaluate, checkpoints: Checkpoints, stopped: Callable[[str], bool]
) -> Iterator[RoundWork]:
    """Work rounds on the real backend."""
    with ImproverBackend.connect() as rounds:
        yield RoundWork(rounds, evaluate, checkpoints, stopped)
