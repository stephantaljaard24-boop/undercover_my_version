"""The context layer as an MCP server: on the laptop one server, on Lambda a new one
for each request behind a Function URL."""

from typing import Any

from mangum import Mangum
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from context.tools import TOOLS


def build_server(on_lambda: bool = False) -> FastMCP:
    """A stateless server of the tools, answering in JSON. On Lambda, the Function
    URL's IAM auth guards it, so DNS rebinding protection, which refuses the
    Function URL's host, is off."""
    security = (
        TransportSecuritySettings(enable_dns_rebinding_protection=False)
        if on_lambda
        else None
    )
    server = FastMCP(
        "UnderCover context",
        stateless_http=True,
        json_response=True,
        transport_security=security,
    )
    for tool in TOOLS:
        server.add_tool(tool)
    return server


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """The entry point of AWS Lambda. A server's session manager runs only once, so
    each request is served by a server of its own."""
    app = build_server(on_lambda=True).streamable_http_app()
    return Mangum(app, lifespan="auto")(event, context)
