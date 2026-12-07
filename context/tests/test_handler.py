"""The context layer as AWS Lambda runs it, behind a Function URL."""

import asyncio
import json
from typing import Any, cast

from context.server import build_server, handler

HOST = "abc.lambda-url.us-east-1.on.aws"


def function_url_event(message: dict) -> dict:
    """A POST to /mcp as a Function URL sends it (payload format 2.0)."""
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": "/mcp",
        "rawQueryString": "",
        "headers": {
            "host": HOST,
            "content-type": "application/json",
            "accept": "application/json, text/event-stream",
        },
        "requestContext": {
            "domainName": HOST,
            "http": {
                "method": "POST",
                "path": "/mcp",
                "protocol": "HTTP/1.1",
                "sourceIp": "203.0.113.9",
                "userAgent": "a test",
            },
            "stage": "$default",
        },
        "body": json.dumps(message),
        "isBase64Encoded": False,
    }


def call(method: str, params: dict | None = None) -> dict:
    """Invoke the handler on a loop of its own: Mangum asks for the thread's loop,
    which an earlier test may have closed."""
    message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        answer = handler(function_url_event(message), cast(Any, None))
    finally:
        loop.close()
        asyncio.set_event_loop(None)
    assert answer["statusCode"] == 200, answer
    return json.loads(answer["body"])


def test_the_handler_lists_the_tools_and_then_calls_one_in_the_same_process():
    listed = call("tools/list")["result"]["tools"]
    names = {tool["name"] for tool in listed}
    assert names == {
        "lookup_term",
        "describe_fields",
        "get_plan",
        "get_claim_rules",
        "search_reference_data",
        "search_documents",
        "read_section",
    }
    answer = call("tools/call", {"name": "get_plan", "arguments": {"plan": "first"}})
    result = answer["result"]
    assert not result.get("isError")
    assert json.loads(result["content"][0]["text"])["plan"] == "first"
    assert call("tools/list")["result"]["tools"]


def test_every_tool_has_a_one_line_description_and_no_optional_input():
    for tool in call("tools/list")["result"]["tools"]:
        description = tool["description"].strip()
        assert description, tool["name"]
        assert len(description.splitlines()) == 1, tool["name"]
        assert set(tool["inputSchema"].get("required", [])) == set(
            tool["inputSchema"].get("properties", {})
        ), tool["name"]
    assert len(build_server()._tool_manager.list_tools()) == 7


def test_a_call_the_context_layer_refuses_is_an_error_result_the_caller_can_see():
    answer = call(
        "tools/call",
        {
            "name": "read_section",
            "arguments": {"document": "claims_manual", "number": 99},
        },
    )
    assert answer["result"]["isError"] is True
    assert "not found" in answer["result"]["content"][0]["text"]
