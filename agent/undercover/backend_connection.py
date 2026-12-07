"""Talking to the UnderCover backend: its address, a request, a refusal and an id
made safe for a path. The agent's two clients are built on it."""

import os
from types import TracebackType
from typing import Self
from urllib.parse import quote

import httpx

from agent.undercover.tool_route import ToolRefused

# A request may wait its turn for a database connection behind many others.
TIMEOUT = 90
KEY_HEADER = "X-API-Key"
KEY_VARIABLE = "UNDERCOVER_API_KEY"


class Refused(ToolRefused):
    """The backend turned a request down, and said why."""

    def __init__(self, status_code: int, reason: str):
        super().__init__(f"Refused ({status_code}): {reason}")
        self.status_code = status_code
        self.reason = reason


def reason_of(detail: object) -> str:
    """The reason in a refusal's detail: plain text, or the messages of a list of
    validation errors."""
    if isinstance(detail, list):
        messages = (str(item.get("msg", item)) for item in detail)
        return "; ".join(m.removeprefix("Value error, ") for m in messages)
    return str(detail)


def part(value: str) -> str:
    """An id as one part of a path, so that no id can reach another address.

    A model chooses these ids. The server reads an encoded slash as a slash, so an
    id that holds one is refused here, as an id that nothing has.
    """
    if "/" in value or value in {".", ".."}:
        raise Refused(404, f"{value} not found")
    return quote(value, safe="")


class BackendConnection:
    """A way to the backend, which sends requests and hears its refusals."""

    def __init__(self, client: httpx.Client):
        self.client = client

    @classmethod
    def connect(cls) -> Self:
        """Connect to the backend at UNDERCOVER_API, or on this machine at port 8000."""
        # Not "localhost", which Windows can take two seconds to connect to.
        url = os.getenv("UNDERCOVER_API", "http://127.0.0.1:8000")
        return cls(httpx.Client(base_url=url, timeout=TIMEOUT))

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.client.close()

    def is_up(self) -> bool:
        """True once the backend answers."""
        try:
            self._send("GET", "/api/health")
        except httpx.TransportError:
            return False
        return True

    def _send(self, method: str, path: str, body: object = None) -> httpx.Response:
        """Send a request. A refusal raises Refused and any other failure raises.

        The key is read as each request goes, since the command line loads `.env`
        after it imports this.
        """
        key = os.getenv(KEY_VARIABLE)
        headers = {KEY_HEADER: key} if key else None
        response = self.client.request(method, path, json=body, headers=headers)
        if response.is_client_error:
            detail = response.json().get("detail", response.text)
            raise Refused(response.status_code, reason_of(detail))
        response.raise_for_status()
        return response
