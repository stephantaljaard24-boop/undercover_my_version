"""The claim agent's tools for a claim, on a route over the test backend."""

from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool

from agent.undercover.backend import Backend
from agent.undercover.direct_route import DirectRoute
from agent.undercover.tool_route import ToolRoute
from agent.undercover.tools import claim_tools

# What the AWS credentials of a test are, so that nothing reads the machine's own.
AWS = {
    "AWS_ACCESS_KEY_ID": "AKIDEXAMPLE",
    "AWS_SECRET_ACCESS_KEY": "secret",
    "AWS_SESSION_TOKEN": "token",
    "AWS_DEFAULT_REGION": "us-east-1",
}
# Nothing listens here, so a test of the app's tools never reaches a context layer.
NO_CONTEXT = "http://127.0.0.1:1/mcp"


def tools_on(
    route: ToolRoute, backend: Backend, claim_id: str = "CLM-1001"
) -> dict[str, BaseTool]:
    """The tools made for a claim, by name, on a route."""
    claim = backend.claim(claim_id)
    return {tool.name: tool for tool in claim_tools(route, claim)}


def tools_for(backend: Backend, claim_id: str = "CLM-1001") -> dict[str, BaseTool]:
    """The tools made for a claim, on the direct route."""
    return tools_on(DirectRoute(backend, NO_CONTEXT), backend, claim_id)


def asked(tool: BaseTool, **arguments: object) -> ToolMessage:
    """What a tool answers a call of the model's with, as a message."""
    return tool.invoke(
        {"name": tool.name, "args": arguments, "id": "call-1", "type": "tool_call"}
    )
