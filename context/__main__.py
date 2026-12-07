"""Serve the context layer on this machine, at http://127.0.0.1:8006/mcp."""

import uvicorn

from context.server import build_server

# Not "localhost", which Windows can take two seconds to connect to.
uvicorn.run(build_server().streamable_http_app(), host="127.0.0.1", port=8006)
