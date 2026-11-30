"""The improver: an agent that follows a recipe to better the claim agent's
configuration. A handler approves whatever it proposes before it takes effect."""

from collections.abc import Callable, Mapping
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    ModelCallLimitMiddleware,
    ModelRequest,
    ModelResponse,
    ModelRetryMiddleware,
    ToolCallRequest,
    hook_config,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from pydantic import ValidationError

from agent.harness import graphs
from agent.harness.approvals import Waiting, approval_of
from agent.harness.model import BUSY, ModelChoice, usage_of
from agent.harness.tools import documented_tool
from agent.undercover.improver_backend import ImproverBackend
from agent.undercover.improver_records import (
    ProposedChange,
    ProposedRecipe,
    RoundState,
)

# The improver's own model, which a free model in MODEL_NAME takes the place of.
MODEL = ModelChoice("openai/gpt-6-luna", "medium")
# A long reply, such as new instructions, takes longer than a claim's calls do.
TIMEOUT = 300
REQUEST = "Please carry out one round of your recipe."
SPENT = "The round has spent its limit."
STOPPED = "The round was stopped."
LIMITED = f"The improver reached its {graphs.MODEL_CALL_LIMIT} model calls."
# How the call limit's own message starts.
LIMIT_MESSAGE = "Model call limits exceeded"
# The tools a handler approves.
PROPOSALS = ("propose_change", "propose_recipe")


def proposal_of(call: Waiting) -> ProposedChange | ProposedRecipe | None:
    """The proposal a call makes, or None when it lacks part of one."""
    args = call.args
    try:
        if call.tool == "propose_change":
            return ProposedChange(
                instructions=args.get("instructions", ""),
                model=args.get("model", ""),
                effort=args.get("reasoning_effort", ""),
                reason=args.get("reason", ""),
            )
        return ProposedRecipe(**args)
    except ValidationError:
        return None


def goes_to_a_handler(state: RoundState, call: Waiting) -> bool:
    """Whether a proposal is one a handler should see: whole, allowed, and of a kind
    the round still takes. Any other goes back to the improver, saving nothing."""
    proposed = proposal_of(call)
    if isinstance(proposed, ProposedChange):
        allowed = state.allows(proposed.model, proposed.effort)
        return allowed and "change" in state.may_propose
    return proposed is not None and "recipe" in state.may_propose


def improver_tools(
    rounds: ImproverBackend, round_id: str, evaluate: Callable[[], str]
) -> list[BaseTool]:
    """The lab's four tools, which the recipe names."""

    @documented_tool
    def read_results() -> str:
        """Read the current version of the claim agent's configuration, its scores,
        its mistakes and weakest explanations on the evaluation set, the earlier
        rounds, the objectives, the spending limit left and the models allowed."""
        return rounds.results_text(round_id)

    @documented_tool
    def propose_change(
        instructions: str, model: str, reasoning_effort: str, reason: str
    ) -> str:
        """Propose a new version of the claim agent's configuration. A handler
        reviews it before it's saved.

        Args:
            instructions: The claim agent's complete instructions
            model: One of the models allowed
            reasoning_effort: A reasoning effort allowed for that model
            reason: Why this change should improve the scores
        """
        if not rounds.round_state(round_id).allows(model, reasoning_effort):
            return (
                f"{model} at {reasoning_effort} isn't allowed. Choose from the "
                "models allowed."
            )
        # The backend saves what the handler approved, not what is given here.
        saved = rounds.save_version(round_id)
        return f"Saved as version {saved.version}. Run the evaluation next."

    @documented_tool
    def run_evaluation() -> str:
        """Run the newest version once on the evaluation set and twice on the
        held-out set, then keep it or roll it back."""
        return evaluate()

    @documented_tool
    def propose_recipe(recipe: str, reason: str) -> str:
        """Propose a new version of your recipe for improving the claim agent. A
        handler reviews it before it's saved.

        Args:
            recipe: The complete new recipe
            reason: What this round showed, and why the new recipe should lead to
                better changes
        """
        saved = rounds.save_recipe(round_id)
        return f"Saved as recipe version {saved.version}."

    return [read_results, propose_change, run_evaluation, propose_recipe]


class RoundMiddleware(AgentMiddleware):
    """Keeps the improver to its round: no call once the round is stopped or spent,
    one tool call at a time, and what each call used recorded."""

    def __init__(self, rounds: ImproverBackend, round_id: str):
        super().__init__()
        self.rounds = rounds
        self.round_id = round_id

    @hook_config(can_jump_to=["end"])
    def before_model(
        self, state: AgentState, runtime: Runtime
    ) -> dict[str, Any] | None:
        current = self.rounds.round_state(self.round_id)
        if current.stopped:
            return {"jump_to": "end", "messages": [AIMessage(STOPPED)]}
        if current.spent_out:
            return {"jump_to": "end", "messages": [AIMessage(SPENT)]}
        return None

    def wrap_model_call(
        self, request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]
    ) -> ModelResponse:
        # So that one reply never holds two proposals.
        settings = {**request.model_settings, "parallel_tool_calls": False}
        response = handler(request.override(model_settings=settings))
        for message in response.result:
            if isinstance(message, AIMessage):
                self.rounds.record_improver_call(self.round_id, usage_of(message))
        return response


def build_improver(
    llm: BaseChatModel,
    rounds: ImproverBackend,
    round_id: str,
    evaluate: Callable[[], str],
    checkpointer: BaseCheckpointSaver,
) -> CompiledStateGraph:
    """The improver for one round, with the round's recipe as its plan. `evaluate`
    runs the new version's evaluations and says how the version fared."""
    recipe = rounds.round_state(round_id).recipe
    instructions = rounds.instructions().replace("{recipe}", recipe)

    def asks(tool: str) -> Callable[[ToolCallRequest], bool]:
        def when(request: ToolCallRequest) -> bool:
            call = Waiting(tool, request.tool_call["args"])
            return goes_to_a_handler(rounds.round_state(round_id), call)

        return when

    # Each keeps a state of its own, which the list's type can't say.
    middleware: list[AgentMiddleware[Any, Any, Any]] = [
        approval_of({tool: asks(tool) for tool in PROPOSALS}),
        ModelCallLimitMiddleware(
            thread_limit=graphs.MODEL_CALL_LIMIT, exit_behavior="end"
        ),
        ModelRetryMiddleware(
            max_retries=graphs.RETRIES,
            retry_on=BUSY,
            on_failure="error",
            initial_delay=graphs.BUSY_DELAY,
            jitter=bool(graphs.BUSY_DELAY),
        ),
        RoundMiddleware(rounds, round_id),
    ]
    return create_agent(
        model=llm,
        tools=improver_tools(rounds, round_id, evaluate),
        system_prompt=instructions,
        middleware=middleware,
        checkpointer=checkpointer,
    )


def ending(result: Mapping[str, Any], state: RoundState) -> str:
    """Why an improver that stopped asking for tools ended its round."""
    last = str(result["messages"][-1].text)
    if last in (SPENT, STOPPED):
        return last
    if last.startswith(LIMIT_MESSAGE):
        return LIMITED
    if state.tried_version is None:
        return "The improver finished without trying a version."
    return "The improver finished."
