"""The key the tests give the backend and the agent, and the headers that carry it."""

from backend import agent_key

AGENT_KEY = "a-test-key-of-at-least-thirty-two-characters"
AGENTS_HEADERS = {agent_key.HEADER: AGENT_KEY}
