"""Stands in for OpenRouter's Decisions endpoint in the tests, so none asks Jev."""

import json
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import cast

PATH = "/api/alpha/decisions"
COST = 0.00002


def answer(
    score: float = 2.0,
    probabilities: tuple[float, ...] = (0.0, 0.1, 0.8, 0.1),
    same_grounds: float = 0.9,
    same_section: float = 0.2,
) -> dict:
    """A reply as Jev gives one: the grade's score and odds, and the two checks."""
    odds = {str(level): odd for level, odd in enumerate(probabilities)}
    return {
        "answers": {
            "grade": {"type": "score", "score": score, "probabilities": odds},
            "same_grounds": {"type": "noul", "noul": same_grounds},
            "same_section": {"type": "noul", "noul": same_section},
        },
        "model": "typesafe/jev-1.13",
        "usage": {"input_tokens": 400, "output_tokens": 10, "cost": COST},
    }


class JudgeServer(ThreadingHTTPServer):
    """Keeps every request, and answers each as the test says."""

    daemon_threads = True
    block_on_close = False

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Decisions)
        self.address = f"http://127.0.0.1:{self.server_address[1]}"
        self.reset()

    def reset(self) -> None:
        self.generation = getattr(self, "generation", 0) + 1
        self.asked: list[dict] = []
        self.delay = 0.0
        # What answers a request: a status and a body.
        self.reply: Callable[[dict], tuple[int, dict]] = lambda _: (200, answer())


class Decisions(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        judge = cast(JudgeServer, self.server)
        length = int(self.headers.get("Content-Length", 0))
        request = json.loads(self.rfile.read(length))
        judge.asked.append({"path": self.path, **request})
        generation = judge.generation
        time.sleep(judge.delay)
        # A slow answer to an earlier test is not for the test that is running now.
        answering = self.path == PATH and generation == judge.generation
        status, body = judge.reply(request) if answering else (404, {"error": {}})
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, format: str, *args: object) -> None:
        """Say nothing about each request."""

    def handle(self) -> None:
        # A caller that gave up waiting is what a slow answer is for.
        with suppress(ConnectionError):
            super().handle()


@contextmanager
def serving() -> Iterator[JudgeServer]:
    server = JudgeServer()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
