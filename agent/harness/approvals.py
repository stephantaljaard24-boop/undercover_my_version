"""The tool call a paused agent waits on, and a person's answer to it, as
LangChain's human-in-the-loop middleware asks and takes them."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain.agents.middleware.human_in_the_loop import InterruptOnConfig
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.types import Command


@dataclass(frozen=True)
class Waiting:
    """A tool call that waits for approval."""

    tool: str
    args: dict[str, Any]


def approval_of(
    needs: Mapping[str, Callable[[ToolCallRequest], bool]],
) -> HumanInTheLoopMiddleware:
    """Pause before the tools named, when their test says so, for a person to
    approve or reject the call."""
    return HumanInTheLoopMiddleware(
        interrupt_on={
            tool: InterruptOnConfig(allowed_decisions=["approve", "reject"], when=when)
            for tool, when in needs.items()
        }
    )


def waiting_call(result: Mapping[str, Any]) -> Waiting | None:
    """The call a run of an agent stopped to ask about, or None if it ended."""
    interrupts = result.get("__interrupt__")
    if not interrupts:
        return None
    (request,) = interrupts[0].value["action_requests"]
    return Waiting(request["name"], request["args"])


def approve() -> Command:
    return Command(resume={"decisions": [{"type": "approve"}]})


def reject(reason: str) -> Command:
    """Turn a call down, with the reason the agent is told."""
    return Command(resume={"decisions": [{"type": "reject", "message": reason}]})
