"""The claim graph: one claim, from the security check to the payment."""

from collections.abc import Callable
from typing import Any, Literal, NamedTuple, cast

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode

from agent.harness.graphs import count_call, require_going, retry_policy
from agent.harness.handoff import Run
from agent.harness.model import usage_of
from agent.undercover.backend import Backend
from agent.undercover.claim_state import ClaimDecision, ClaimState
from agent.undercover.customer_memory import CustomerMemory, remembering
from agent.undercover.decision_recording import (
    paying,
    recording,
    waiting_for_sign_off,
)
from agent.undercover.records import Claim, Configuration
from agent.undercover.screening import SECTION, Unreadable, screen_claim
from agent.undercover.tool_route import ToolRoute
from agent.undercover.tools import claim_tools


class ClaimModels(NamedTuple):
    """The two models a claim uses: the claim agent's, and the check's."""

    agent: BaseChatModel
    checker: BaseChatModel


class ClaimAccess(NamedTuple):
    """What a graph reaches a claim through: the backend for its records, the route
    for its tools and payment, the claim itself, and the memory of its customer."""

    backend: Backend
    route: ToolRoute
    claim: Claim
    # None when memory is off, or the claim is an evaluation's.
    memory: CustomerMemory | None = None


def screener(
    backend: Backend, checker: BaseChatModel, run: Run | None
) -> Callable[..., dict[str, Any]]:
    """The node that has the check read the claim, and keeps what it found as the
    claim's first step. A claim with an instruction in it is filled in as a referral."""

    def screen(state: ClaimState) -> dict[str, Any]:
        claim_id = state["claim_id"]
        screening = screen_claim(backend, checker, claim_id, run)
        backend.add_step(claim_id, "reply", f"Security check: {screening.reason}")
        if not screening.instructions_found:
            return {"flagged": False}
        return {
            "flagged": True,
            "decision": "refer",
            "payout": "0.00",
            "explanation": screening.reason,
            "policy_section": SECTION,
            "decided_by": SECTION,
        }

    return screen


def after_screen(state: ClaimState) -> Literal["agent", "record"]:
    """Work a claim the check passed, or record the referral it made."""
    return "record" if state["flagged"] else "agent"


def after_agent(state: ClaimState) -> Literal["tools", "decide"]:
    """Run the tools the model asked for, or move on to the decision."""
    last = state["messages"][-1]
    return "tools" if isinstance(last, AIMessage) and last.tool_calls else "decide"


def nothing_to_remember(state: ClaimState) -> dict[str, Any]:
    """The place a claim passes with memory off."""
    return {}


def after_remember(state: ClaimState) -> str:
    """End, or pay an approval, unless the backend says it needs a sign-off, which
    pays it."""
    if state["decision"] != "approve":
        return END
    return "sign_off" if state["needs_sign_off"] else "pay"


def after_record(state: ClaimState) -> str:
    """Go back to the model if the record was refused, and on otherwise."""
    return "agent" if state.get("refused") else "remember"


def after_pay(state: ClaimState) -> str:
    """End, unless the payment was refused and now waits for a sign-off."""
    return "sign_off" if state["needs_sign_off"] else END


def asker(
    backend: Backend, instructions: str, run: Run | None
) -> Callable[[Runnable, str, list[AnyMessage]], AIMessage]:
    """How the graph calls its model: not once the run is asked to stop, and with
    what each call used recorded under the run."""
    system = SystemMessage(instructions)

    def ask(model: Runnable, claim_id: str, messages: list[AnyMessage]) -> AIMessage:
        """Call the model and record what the call used, whatever it answered."""
        if run:
            require_going(run.stopped)
        reply = cast(AIMessage, model.invoke([system, *messages]))
        run_id = run.run_id if run else None
        backend.record_model_call(claim_id, run_id, usage_of(reply))
        return reply

    return ask


def build_claim_graph(
    access: ClaimAccess,
    models: ClaimModels,
    configuration: Configuration,
    checkpointer: BaseCheckpointSaver,
    run: Run | None = None,
) -> CompiledStateGraph:
    """Build the graph that works one claim, saving its progress after every step.

    A claim is checked for hidden instructions first, and one that has them is
    referred without the claim agent's model ever seeing it. Each model call is
    recorded under the run, if the claim is worked in one, and none is made once
    the run is asked to stop.
    """
    backend = access.backend
    tools = claim_tools(access.route, access.claim, access.memory)
    with_tools = models.agent.bind_tools(tools)
    decider = models.agent.bind_tools([ClaimDecision], tool_choice="ClaimDecision")
    ask = asker(backend, configuration.instructions, run)
    maker = f"UnderCover Agent, version {configuration.version}"

    def agent(state: ClaimState) -> dict[str, Any]:
        """Call the model with the conversation so far."""
        calls = count_call(state["model_calls"])
        reply = ask(with_tools, state["claim_id"], state["messages"])
        return {"messages": [reply], "model_calls": calls}

    def decide(state: ClaimState) -> dict[str, Any]:
        """Turn the agent's work into a decision."""
        calls = count_call(state["model_calls"])
        request = HumanMessage("Record your decision on this claim.")
        reply = ask(decider, state["claim_id"], [*state["messages"], request])
        if not reply.tool_calls:
            raise ValueError("The model gave no decision")
        decision = ClaimDecision(**reply.tool_calls[0]["args"])
        answer = decision.model_dump()
        return {
            "messages": [reply],
            "model_calls": calls,
            "decided_by": maker,
            **answer,
        }

    retry = retry_policy()
    builder = StateGraph(ClaimState)
    # The check asks again itself when it can't read an answer, so that isn't retried.
    again = retry_policy(Unreadable)
    builder.add_node(
        "screen", screener(backend, models.checker, run), retry_policy=again
    )
    builder.add_node("agent", agent, retry_policy=retry)
    builder.add_node("tools", ToolNode(tools), retry_policy=retry)
    builder.add_node("decide", decide, retry_policy=retry)
    builder.add_node("record", recording(backend), retry_policy=retry)
    if access.memory:
        remember = remembering(backend, access.memory, access.claim.customer_id)
        builder.add_node("remember", remember, retry_policy=retry)
    else:
        builder.add_node("remember", nothing_to_remember)
    builder.add_node("sign_off", waiting_for_sign_off())
    builder.add_node("pay", paying(backend, access.route), retry_policy=retry)
    builder.add_edge(START, "screen")
    builder.add_conditional_edges("screen", after_screen, ["agent", "record"])
    builder.add_conditional_edges("agent", after_agent, ["tools", "decide"])
    builder.add_edge("tools", "agent")
    builder.add_edge("decide", "record")
    builder.add_conditional_edges("record", after_record, ["agent", "remember"])
    builder.add_conditional_edges("remember", after_remember, ["sign_off", "pay", END])
    builder.add_edge("sign_off", END)
    builder.add_conditional_edges("pay", after_pay, ["sign_off", END])
    return builder.compile(checkpointer=checkpointer)
