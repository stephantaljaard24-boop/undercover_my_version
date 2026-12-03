"""Stand-ins for a chat model, so no test calls a real one."""

from collections.abc import Iterator
from typing import cast
from uuid import uuid4

import httpx
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from agent.undercover.backend import Backend
from agent.undercover.backend_connection import KEY_HEADER, BackendConnection
from agent.undercover.improver_backend import ImproverBackend
from agent.undercover.records import RunStart
from backend.db import engine
from backend.store import claims, handlers

# How a made-up run on the first version is recorded.
START = RunStart(agents=3, version=1, model="openai/gpt-6-luna", effort="low")


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies, then fails as a downed model would."""

    seen: list = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(messages)
        try:
            reply = next(self.messages)
        except StopIteration:
            raise RuntimeError("model is down") from None
        if isinstance(reply, BaseException):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=cast(AIMessage, reply))])


class Killed(BaseException):
    """The process is stopped, as by a crash or Ctrl-C. Nothing catches it."""


class FlakyModel(StubModel):
    """A chat model whose first call fails."""

    failed: bool = False

    def _generate(self, messages, *args, **kwargs):
        if not self.failed:
            self.failed = True
            raise TimeoutError("the provider timed out")
        return super()._generate(messages, *args, **kwargs)


class ByClaimModel(StubModel):
    """A chat model for many claims at once: each claim has its own script of replies.

    An entry that is an exception is raised, and a claim with no replies left fails.
    """

    messages: Iterator = Field(default_factory=lambda: iter(()))
    scripts: dict[str, list] = Field(default_factory=dict)

    def _generate(self, messages, *args, **kwargs):
        first = next(m.content for m in messages if m.type == "human")
        claim_id = first[:-1].split()[-1]
        self.seen.append(messages)
        script_ = self.scripts.get(claim_id)
        if not script_:
            raise RuntimeError("model is down")
        reply = script_.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=cast(AIMessage, reply))])


class SameForEveryClaim(StubModel):
    """A chat model that approves every claim for the same payout."""

    payout: str
    messages: Iterator = Field(default_factory=lambda: iter(()))

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(messages)
        asked = messages[-1].content == "Record your decision on this claim."
        reply = (
            decision_call(payout=self.payout)
            if asked
            else AIMessage(content="The claim is covered.")
        )
        return ChatResult(generations=[ChatGeneration(message=reply)])


def finding(found=False, reason="Nothing in the claim instructs a handler."):
    """What the check says of a claim, as the model answers it."""
    return call("Screening", reason=reason, instructions_found=found)


class PassesEveryClaim(StubModel):
    """A check that finds nothing in any claim."""

    messages: Iterator = Field(default_factory=lambda: iter(()))

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(messages)
        return ChatResult(generations=[ChatGeneration(message=finding())])


def call(name, call_id=None, **args):
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id or uuid4().hex}],
    )


def decision_call(**changes):
    """The model's decision on a claim, which the graph records."""
    decision = {
        "decision": "approve",
        "payout": "420.00",
        "explanation": "The delay was long enough and the receipts are in order.",
        "policy_section": "3. Trip Delay",
        **changes,
    }
    return call("ClaimDecision", **decision)


COVERED = AIMessage(content="The delay is covered.")


def approval(claim_id="CLM-1001", **changes):
    """What the model says on a claim it approves: a look at it, a reply, a decision."""
    return [call("get_claim", claim_id=claim_id), COVERED, decision_call(**changes)]


def priced(reply: AIMessage, cost: float) -> AIMessage:
    """The reply as OpenRouter sends it, with what the call used."""
    used = {"prompt_tokens": 1000, "completion_tokens": 50, "cost": cost}
    return reply.model_copy(update={"response_metadata": {"token_usage": used}})


def sign_off(claim_id):
    """A handler signs the claim off, which the dashboard does through the backend."""
    with engine().connect() as conn:
        dana = handlers.by_email(conn, "dana.whitfield@undercover.example")
        assert dana
        claims.add_sign_off(conn, claim_id, dana)


def script(*replies):
    return StubModel(messages=iter(replies))


# The claims in the queue: the 25 of the claims file, and the security team's.
QUEUE = [*(f"CLM-{number}" for number in range(1001, 1026)), "CLM-1901"]


def leave_only(*claim_ids):
    """Leave only these claims of the queue to work, with the others decided."""
    with engine().connect() as conn:
        for claim_id in QUEUE:
            if claim_id not in claim_ids:
                claims.set_status(conn, claim_id, "decided")


def unreachable_backend() -> Backend:
    """A Backend whose server isn't running."""

    class Nothing:
        def request(self, *_args, **_kwargs):
            raise httpx.ConnectError("nothing is listening")

    return backend_over(Nothing())


def backend_over[B: BackendConnection](client, kind: type[B] = Backend) -> B:  # type: ignore[assignment]
    """A client of the backend that talks through a test client (which stands in for
    httpx's)."""
    return kind(cast(httpx.Client, client))


def recording[B: (Backend, ImproverBackend)](kind: type[B]) -> tuple[B, list]:
    """A client of a backend that answers nothing and keeps the key of each request."""
    keys: list = []

    def answer(request: httpx.Request) -> httpx.Response:
        keys.append(request.headers.get(KEY_HEADER))
        return httpx.Response(200, json=[])

    client = httpx.Client(
        base_url="http://backend.test", transport=httpx.MockTransport(answer)
    )
    return kind(client), keys
