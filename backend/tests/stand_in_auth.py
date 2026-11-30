"""Stands in for Supabase Auth in the tests: it signs tokens with a key of its own and
serves the public key, so no test reaches the real project."""

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm

from backend.sign_in import ALGORITHMS, AUDIENCE, KEYS_PATH

KID = "a-test-key"
KEY = ec.generate_private_key(ec.SECP256R1())


def public_keys() -> bytes:
    public = json.loads(ECAlgorithm.to_jwk(KEY.public_key()))
    key = {**public, "kid": KID, "alg": ALGORITHMS[0], "use": "sig"}
    return json.dumps({"keys": [key]}).encode()


def token(
    email: str = "dana.whitfield@undercover.example",
    *,
    key: ec.EllipticCurvePrivateKey = KEY,
    audience: str = AUDIENCE,
    expires_in: int | None = 3600,
) -> str:
    """A token as Supabase Auth signs one, right or wrong in the way asked for."""
    claims: dict[str, object] = {"sub": email, "email": email, "aud": audience}
    if expires_in is not None:
        claims["exp"] = int(time.time()) + expires_in
    return jwt.encode(claims, key, algorithm=ALGORITHMS[0], headers={"kid": KID})


def bearer(value: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {value}"}


def signed_in(name: str = "dana.whitfield") -> dict[str, str]:
    """The headers of a handler's request."""
    return bearer(token(f"{name}@undercover.example"))


class Keys(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        found = self.path == KEYS_PATH
        self.send_response(200 if found else 404)
        self.end_headers()
        if found:
            self.wfile.write(public_keys())

    def log_message(self, format: str, *args: object) -> None:
        """Say nothing about each request."""


@contextmanager
def serving() -> Iterator[str]:
    """Serve the public key on a free port, and give the address."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Keys)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
