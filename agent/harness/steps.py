"""Running a graph and turning its messages into steps."""

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

from agent.harness import tracing

RESULT_LIMIT = 400
PAUSED = "paused"


@dataclass(frozen=True)
class Taken:
    """One step of a graph's work: its kind, its text and what a tool left besides
    its answer, if anything."""

    kind: str
    text: str
    artifact: Any = None
    # For a tool call, the tool's name, and the text is its arguments.
    tool: str = ""


def steps_of(message: BaseMessage) -> list[Taken]:
    """Turn a message into steps. A tool that refused gives a refusal."""
    if isinstance(message, ToolMessage):
        text = message.text
        if len(text) > RESULT_LIMIT:
            text = text[:RESULT_LIMIT] + "..."
        kind = "refusal" if message.status == "error" else "tool_result"
        return [Taken(kind, text, message.artifact)]
    if isinstance(message, AIMessage):
        if message.tool_calls:
            return [
                Taken("tool_call", json.dumps(call["args"]), tool=call["name"])
                for call in message.tool_calls
            ]
        return [Taken("reply", message.text)]
    return []


def stream_steps(
    graph: CompiledStateGraph,
    graph_input: Any,
    thread_id: str,
    tags: list[str] | None = None,
) -> Iterator[Taken]:
    """Run the graph and yield each step as it happens, then PAUSED if it paused.

    The input is what to start a thread with, a Command to resume it, or None to
    carry on from the last saved step. With tags, the run is traced in a Langfuse
    session named for the thread.
    """
    config = tracing.settings(thread_id, tags) if tags is not None else RunnableConfig()
    config["configurable"] = {"thread_id": thread_id}
    durability = "sync" if graph.checkpointer else None
    chunks = graph.stream(
        graph_input, config=config, stream_mode="updates", durability=durability
    )
    for chunk in chunks:
        for node, update in chunk.items():
            if node == "__interrupt__":
                yield Taken(PAUSED, "")
                continue
            for message in (update or {}).get("messages", []):
                yield from steps_of(message)


def run_graph(
    graph: CompiledStateGraph,
    graph_input: Any,
    thread_id: str,
    on_step: Callable[[Taken], object] | None = None,
    tags: list[str] | None = None,
) -> bool:
    """Run a graph and hand each step to on_step.

    True when the run paused and is waiting to be resumed.
    """
    paused = False
    try:
        for step in stream_steps(graph, graph_input, thread_id, tags):
            if step.kind == PAUSED:
                paused = True
            elif on_step:
                on_step(step)
    finally:
        if tags is not None:
            tracing.flush()
    return paused
