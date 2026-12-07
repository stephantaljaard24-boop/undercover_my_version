"""One MCP tool call from synchronous code, on an event loop of its own."""

import asyncio

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError
from mcp.types import CallToolResult, TextContent

from agent.undercover.tool_route import ToolRefused

TIMEOUT = 60


async def call_async(
    url: str, tool: str, arguments: dict, auth: httpx.Auth | None
) -> CallToolResult:
    client = httpx.AsyncClient(auth=auth, timeout=TIMEOUT)
    async with client, streamable_http_client(url, http_client=client) as streams:
        read, write, _ = streams
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await session.call_tool(tool, arguments)


def call_tool(
    url: str, tool: str, arguments: dict, auth: httpx.Auth | None = None
) -> str:
    """Call a tool of an MCP server and give its answer as text.

    The call runs on a new loop that is closed after it and is never the thread's
    own: asyncio.run would leave the main thread with no loop, which a test of the
    Lambda handler needs. A tool that refused raises ToolRefused; the Gateway's
    own refusal is the MCP client's McpError, which the client's task group wraps.
    """
    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(call_async(url, tool, arguments, auth))
    except* McpError as errors:
        refusal: BaseException = errors
        while isinstance(refusal, BaseExceptionGroup):
            refusal = refusal.exceptions[0]
        raise refusal from None
    finally:
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()
    text = "\n".join(c.text for c in result.content if isinstance(c, TextContent))
    if result.isError:
        raise ToolRefused(text)
    return text
