"""Turning what the harness saw into the steps the backend keeps."""

from collections.abc import Callable

from agent.harness.steps import Taken
from agent.undercover.backend import Backend
from agent.undercover.records import Source
from agent.undercover.tool_route import GatewayRefused, ToolRoute


def recorder(
    backend: Backend, route: ToolRoute, claim_id: str
) -> Callable[[Taken], None]:
    """What records each step of a claim's work: a tool call is named as the route
    names it, an answer from the context layer is a lookup for each file it came
    from, and a refusal that starts as the Gateway's do is the Gateway's."""

    def record(step: Taken) -> None:
        text = step.text
        if step.kind == "tool_call":
            text = f"{route.name_of(step.tool)} {text}"
        if step.kind == "tool_result" and isinstance(step.artifact, dict):
            if "found" in step.artifact:
                notes = "\n".join(step.artifact["found"]) or "Nothing found."
                text = f"Searched the memory for {step.artifact['searched']}:\n{notes}"
                backend.add_step(claim_id, "memory_search", text)
                return
            # A search that found nothing came from no file, and is still a lookup.
            sources = [Source(**s) for s in step.artifact["sources"]] or [None]
            for source in sources:
                backend.add_step(
                    claim_id, "lookup", step.artifact["looked_up"], source=source
                )
            return
        gateway = step.kind == "refusal" and text.startswith(GatewayRefused.OPENING)
        refused_by = "gateway" if gateway else None
        backend.add_step(claim_id, step.kind, text, refused_by=refused_by)

    return record
