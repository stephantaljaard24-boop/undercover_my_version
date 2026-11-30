"""The dispatcher: works a run's claims, up to N at once, with no model.

It saves no progress of its own. The backend and each claim's thread say what is
left, which is what the next dispatch reads.
"""

import operator
from collections.abc import Callable
from typing import Annotated, Any, TypedDict, cast

from langgraph.errors import NodeError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Send

from agent.harness.graphs import waiting_policy
from agent.harness.handoff import Run, Work, hand_off
from agent.harness.locks import Locks
from agent.harness.model import BUSY, ModelChoice, chosen_model
from agent.undercover.backend import Backend
from agent.undercover.records import RunStart

# The queue's claims a dispatch works.
TO_WORK = ("in_progress", "waiting")


class Dispatch(TypedDict):
    """A run, the claims it works, and a line for each one worked."""

    run: Run
    claim_ids: list[str]
    lines: Annotated[list[str], operator.add]


class Item(TypedDict):
    """One claim of a run, as a claim agent's place receives it."""

    run: Run
    claim_id: str


class Dispatcher:
    """Hands a run's claims to claim agents and records the run.

    `work` works one claim, `locks` keeps it to one piece of work at a time, and
    `report` is told how each claim ended.
    """

    def __init__(
        self,
        backend: Backend,
        work: Work,
        locks: Locks,
        report: Callable[[str], object] = print,
    ):
        self.backend = backend
        self.work = work
        self.locks = locks
        self.report = report

    def dispatch(self, agents: int) -> list[str]:
        """Work every claim in the queue that is in progress or waiting."""
        run_id = self.backend.create_dispatch(self.start_on_current(agents))

        def claims_to_work() -> list[str]:
            claim_ids = self.queue_to_work()
            self.backend.set_run_claims(run_id, claim_ids)
            return claim_ids

        return self.run(Run(run_id), claims_to_work, agents)

    def evaluate(self, set_name: str, tiny: bool, agents: int) -> list[str]:
        """Work a new evaluation's copies of a set, whole or tiny.

        A copy that waits for a sign-off is finished, because nobody signs it off.
        """
        start = self.start_on_current(agents)
        evaluation = self.backend.create_evaluation(set_name, tiny, start)
        run = Run(evaluation.run_id, keep_paused=False)
        return self.run(run, lambda: evaluation.claim_ids, agents)

    def start_on_current(self, agents: int) -> RunStart:
        """How a run on the current version of the configuration is recorded."""
        current = self.backend.configuration(None)
        choice = chosen_model(ModelChoice(current.model, current.effort))
        return RunStart(
            agents=agents,
            version=current.version,
            model=choice.name,
            effort=choice.effort,
        )

    def queue_to_work(self) -> list[str]:
        """The queue's claims to work, oldest submitted first.

        A claim that other work holds, such as one being resumed, is left to it.
        """
        claims = [c for c in self.backend.queue() if c.status in TO_WORK]
        claims.sort(key=lambda c: (c.submitted_on, c.claim_id))
        return [c.claim_id for c in claims if not self.locks.held(c.claim_id)]

    def run(
        self, run: Run, claims_to_work: Callable[[], list[str]], agents: int
    ) -> list[str]:
        """Work a recorded run's claims, then finish it, or mark it stopped."""
        graph = self.graph(claims_to_work)
        try:
            state = graph.invoke({"run": run, "lines": []}, {"max_concurrency": agents})
            self.backend.finish_run(run.run_id)
        except Exception:
            self.backend.stop_running_runs()
            raise
        return state["lines"]

    def graph(self, claims_to_work: Callable[[], list[str]]) -> CompiledStateGraph:
        """The graph that lists a run's claims and sends each to a claim agent."""

        def list_claims(state: Dispatch) -> dict[str, list[str]]:
            return {"claim_ids": claims_to_work()}

        def fan_out(state: Dispatch) -> list[Send]:
            return [
                Send("work_claim", Item(run=state["run"], claim_id=claim_id))
                for claim_id in state["claim_ids"]
            ]

        builder = StateGraph(Dispatch)
        builder.add_node("list_claims", list_claims)
        builder.add_node(
            "work_claim",
            self.work_claim,
            input_schema=Item,
            retry_policy=waiting_policy(BUSY),
            # LangGraph's types leave out the error it hands a handler.
            error_handler=cast(Any, self.leave),
        )
        builder.add_edge(START, "list_claims")
        builder.add_conditional_edges("list_claims", fan_out, ["work_claim"])
        builder.add_edge("work_claim", END)
        return builder.compile()

    def work_claim(self, state: Item) -> dict[str, list[str]]:
        """Work one claim, and once more if it failed and went back to the queue."""
        claim_id = state["claim_id"]
        with self.locks.of(claim_id):
            handled = hand_off(self.work, claim_id, state["run"])
            if handled.again:
                self.report(handled.line)
                handled = hand_off(self.work, claim_id, state["run"])
        self.report(handled.line)
        return {"lines": [handled.line]}

    def leave(self, state: Item, error: NodeError) -> dict[str, list[str]]:
        """Leave a claim for the next dispatch, so that no error ends this one."""
        problem = f"{type(error.error).__name__}: {error.error}"
        line = f"{state['claim_id']}: not finished ({problem}), left for a dispatch"
        self.report(line)
        return {"lines": [line]}
