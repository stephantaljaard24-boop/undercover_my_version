"""Working one claim on its graph, carrying it on after a stop, and putting right
what goes wrong."""

from functools import partial

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command

from agent.harness.checkpoints import Checkpoints
from agent.harness.graphs import Stopped
from agent.harness.handoff import Handled, Run
from agent.harness.model import BUSY, ModelChoice, chat_model, chosen_model
from agent.harness.steps import run_graph
from agent.harness.timing import timed
from agent.undercover.backend import Backend, Refused
from agent.undercover.claim_graph import ClaimAccess, ClaimModels, build_claim_graph
from agent.undercover.claim_state import initial_input
from agent.undercover.customer_memory import choose_memory
from agent.undercover.records import Claim
from agent.undercover.route_choice import choose_route
from agent.undercover.screening import checking_model
from agent.undercover.step_recording import recorder


def describe(claim: Claim, problem: str | None) -> str:
    """Say in one line how a claim ended up."""
    if claim.status == "needs_handler":
        return f"failed again ({problem}), left for a handler"
    if claim.status == "waiting":
        return f"failed ({problem}), back in the queue"
    if claim.decision is None:
        return f"in an unexpected state ({claim.status})"
    line = claim.decision.decision
    if line == "approve":
        line += f" ${claim.decision.payout}"
        if claim.status == "awaiting_sign_off":
            line += ", payment waiting for sign-off"
        else:
            line += ", paid" if claim.payment else ", not paid yet"
    if problem:
        line += f" (stopped: {problem}; it can be carried on)"
    return line


class ClaimAgent:
    """Works claims on the backend, saving each claim's progress in the checkpoints.

    What the work uses is recorded under the run it is part of, if any. A busy
    model, or a run asked to stop, is not the claim's failure: its error is raised,
    and the claim stays in progress.
    """

    def __init__(
        self,
        backend: Backend,
        checkpoints: Checkpoints,
        llm: BaseChatModel | None = None,
        checker: BaseChatModel | None = None,
    ):
        self.backend = backend
        self.checkpoints = checkpoints
        self.llm = llm
        self.checker = checker

    def work_claim(self, claim_id: str, run: Run | None = None) -> Handled:
        """Start a claim on a new thread and work it; say what happened."""
        try:
            claim = self.backend.start_claim(claim_id)
        except Refused as refusal:
            return Handled(f"{claim_id}: not started ({refusal.reason})")
        return self.settle(claim_id, claim.thread_id, run)

    def pick_up(self, claim_id: str, run: Run | None = None) -> Handled:
        """Carry on a claim that is in progress, or else start it."""
        if self.backend.claim(claim_id).status == "in_progress":
            return self.carry_on(claim_id, run=run)
        return self.work_claim(claim_id, run)

    def carry_on(
        self, claim_id: str, paused_only: bool = False, run: Run | None = None
    ) -> Handled:
        """Carry on a claim in progress from the last step its thread saved.

        That is not a new attempt. With paused_only it acts only on a claim a
        handler has signed off, which the backend has already paid and decided.
        """
        claim = self.backend.claim(claim_id)
        if paused_only:
            carry = claim.sign_off is not None and claim.status == "decided"
        else:
            carry = claim.status == "in_progress"
        if not carry or claim.thread_id is None:
            return Handled(f"{claim_id}: nothing to carry on ({claim.status})")
        return self.settle(claim_id, claim.thread_id, run, paused_only)

    def drive(
        self,
        claim_id: str,
        thread_id: str,
        run: Run | None = None,
        paused_only: bool = False,
    ) -> None:
        """Run a claim's graph until it ends or waits for a handler's sign-off.

        The graph is built from the configuration of the run, or from the current
        one outside a run.

        A thread with no saved step is started, one that stopped partway is
        carried on, and one that paused is resumed once the backend has the
        sign-off. With paused_only it does nothing else. In a run that keeps no
        paused work, a claim that pauses is finished and its progress deleted.
        """
        backend = self.backend
        run_id = run.run_id if run else None
        tags = [claim_id, run_id, *run.tags] if run else [claim_id]
        configuration = backend.configuration(run_id)
        wanted = ModelChoice(configuration.model, configuration.effort)
        llm = self.llm or chat_model(chosen_model(wanted))
        checker = self.checker or checking_model()
        route = choose_route(backend)
        # An evaluation's copy of a claim leaves nothing in the customer's memory.
        memory = None if run and run.evaluation else choose_memory()
        with self.checkpoints() as saver:
            graph = build_claim_graph(
                ClaimAccess(backend, route, backend.claim(claim_id), memory),
                ClaimModels(llm, checker),
                configuration,
                saver,
                run,
            )
            config = RunnableConfig(configurable={"thread_id": thread_id})
            while True:
                state = graph.get_state(config)
                if state.interrupts:
                    signed = backend.claim(claim_id).sign_off
                    if signed is None:
                        if run and not run.keep_paused:
                            saver.delete_thread(thread_id)
                        return
                    graph_input = Command(resume={"handler": signed.signed_off_by})
                elif paused_only or (state.values and not state.next):
                    return
                elif state.next:
                    graph_input = None
                else:
                    graph_input = initial_input(claim_id)
                paused = run_graph(
                    graph,
                    graph_input,
                    thread_id,
                    on_step=recorder(backend, route, claim_id),
                    tags=tags,
                )
                if not paused:
                    return

    def settle(
        self,
        claim_id: str,
        thread_id: str,
        run: Run | None,
        paused_only: bool = False,
    ) -> Handled:
        """Work a claim's thread, time the work and say how it ended.

        A claim with no decision after an error goes back in the queue. One with
        a decision stays in progress on its thread, to be carried on.
        """
        run_id = run.run_id if run else None
        record = partial(self.backend.record_work_time, claim_id, run_id)
        problem = None
        try:
            with timed(record):
                self.drive(claim_id, thread_id, run, paused_only)
        except (*BUSY, Stopped):
            raise
        except Exception as error:
            problem = f"{type(error).__name__}: {error}"
        claim = self.backend.claim(claim_id)
        if claim.status == "in_progress" and claim.decision is None:
            problem = problem or "the agent ended without a decision"
            claim = self.backend.fail_claim(claim_id, problem)
        line = f"{claim_id}: {describe(claim, problem)}"
        return Handled(line, again=claim.status == "waiting")
