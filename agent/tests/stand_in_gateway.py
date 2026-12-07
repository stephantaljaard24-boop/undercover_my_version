"""Stands in for an AgentCore Gateway in the tests: an MCP server over streamable HTTP
that names its tools as the Gateway does, passes the app's tools on to the app under
test, applies the Policy's one rule, and keeps every call it was asked."""

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

from fastapi.testclient import TestClient

from agent.undercover.tool_route import APP, CONTEXT, SEPARATOR
from context.tools import TOOLS as CONTEXT_TOOLS

# The context layer's tools by name.
TOOLS = {tool.__name__: tool for tool in CONTEXT_TOOLS}

# The Policy refuses a payment over this.
PAYMENT_LIMIT = 1000
DENIED = "Tool Execution Denied: the Policy forbids this call"

# What the app answers a call with, as the Gateway turns it into its API request.
REQUESTS: dict[str, Callable[[dict[str, Any]], tuple[str, str, dict | None]]] = {
    "get_claim": lambda a: ("GET", f"/api/claims/{a['claim_id']}", None),
    "get_policy": lambda a: ("GET", f"/api/policies/{a['policy_id']}", None),
    "get_customer": lambda a: (
        "GET",
        f"/api/customers/{a['customer_id']}",
        None,
    ),
    "calculate_payout": lambda a: (
        "POST",
        f"/api/claims/{a['claim_id']}/payout-calculation",
        {k: a[k] for k in ("benefit", "lines", "paid_by_others")},
    ),
    "pay_claim": lambda a: (
        "POST",
        f"/api/claims/{a['claim_id']}/payment",
        {"amount": a["amount"]},
    ),
}


class GatewayServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False

    def __init__(self, app: TestClient) -> None:
        super().__init__(("127.0.0.1", 0), Gateway)
        self.url = f"http://127.0.0.1:{self.server_address[1]}/mcp"
        self.app = app
        # Every call: its tool, its arguments and the headers it came with.
        self.calls: list[tuple[str, dict, dict[str, str]]] = []
        # Tools the Policy refuses, whatever they are given.
        self.denied: set[str] = set()

    def ask_context(
        self, operation: str, arguments: dict[str, Any]
    ) -> tuple[bool, str]:
        """The context layer's own tool, called in this process, as its server does:
        a call it can't answer is an error result."""
        try:
            return False, TOOLS[operation](**arguments).model_dump_json()
        except ValueError as refusal:
            return True, str(refusal)

    def answer(self, name: str, arguments: dict[str, Any]) -> tuple[bool, str]:
        """The result of a call: whether it is an error, and its text. A call the
        Policy refuses raises, and the handler makes a protocol error of it."""
        target, _, operation = name.partition(SEPARATOR)
        if name in self.denied or (
            name == f"{APP}{SEPARATOR}pay_claim"
            and float(arguments["amount"]) > PAYMENT_LIMIT
        ):
            raise PermissionError(DENIED)
        if target == CONTEXT:
            return self.ask_context(operation, arguments)
        method, path, body = REQUESTS[operation](arguments)
        response = self.app.request(method, path, json=body)
        return response.is_error, response.text


class Gateway(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        gateway = cast(GatewayServer, self.server)
        length = int(self.headers.get("Content-Length", 0))
        message = json.loads(self.rfile.read(length))
        if "id" not in message:
            self.reply(202, None)
            return
        method, params = message["method"], message.get("params", {})
        if method == "initialize":
            result = {
                "protocolVersion": params["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "stand-in gateway", "version": "1"},
            }
            self.reply(200, {"jsonrpc": "2.0", "id": message["id"], "result": result})
            return
        if method != "tools/call":
            self.reply(
                200, {"jsonrpc": "2.0", "id": message["id"], "result": {"tools": []}}
            )
            return
        name, arguments = params["name"], params["arguments"]
        gateway.calls.append((name, arguments, dict(self.headers)))
        try:
            is_error, text = gateway.answer(name, arguments)
        except PermissionError as refusal:
            error = {"code": -32002, "message": str(refusal)}
            self.reply(200, {"jsonrpc": "2.0", "id": message["id"], "error": error})
            return
        result = {"content": [{"type": "text", "text": text}], "isError": is_error}
        self.reply(200, {"jsonrpc": "2.0", "id": message["id"], "result": result})

    def do_GET(self) -> None:
        self.reply(405, None)

    def do_DELETE(self) -> None:
        self.reply(200, None)

    def reply(self, status: int, body: dict | None) -> None:
        payload = json.dumps(body).encode() if body is not None else b""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        """Say nothing about each request."""

    def handle(self) -> None:
        with suppress(ConnectionError):
            super().handle()


@contextmanager
def serving(app: TestClient) -> Iterator[GatewayServer]:
    server = GatewayServer(app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
