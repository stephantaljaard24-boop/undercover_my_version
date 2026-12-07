"""Stand-ins for working rounds in the tests: a scripted improver, a claim model that
answers as well as its instructions let it, and the round work over the test backend."""

from collections.abc import Iterator
from contextlib import contextmanager, nullcontext

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.base import BaseCheckpointSaver
from pydantic import Field
from sqlalchemy import select

from agent.dispatcher import Dispatcher
from agent.harness.locks import Locks
from agent.round_work import Answer, RoundWork
from agent.tests.stubs import StubModel, backend_over, call, decision_call, priced
from agent.undercover import claim_agent
from agent.undercover.claim_agent import ClaimAgent
from agent.undercover.improver_backend import ImproverBackend
from backend import schema
from backend.db import engine
from backend.main import app
from backend.run_models import HandlerDecision
from backend.store import answers
from backend.tests.playing_the_service import create_round, recorded, run_planned
from backend.tests.stand_in_auth import signed_in

SECOND = "Decide the claim with great care, as version 2 says."
LUNA = "openai/gpt-6-luna"
APPROVED = Answer("Dana Whitfield", True, "")


def proposes_change(instructions: str = SECOND, effort: str = "medium", **changes):
    args = {
        "instructions": instructions,
        "model": LUNA,
        "reasoning_effort": effort,
        "reason": "Care should help.",
        **changes,
    }
    return priced(call("propose_change", **args), 0.001)


def says(text: str = "Done."):
    return priced(AIMessage(content=text), 0.001)


def asks(tool: str, **args):
    return priced(call(tool, **args), 0.001)


class Improver(StubModel):
    """A scripted improver, which keeps how its tools were bound."""

    bound: list = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        self.bound.append(([t.name for t in tools], kwargs))
        return self


class Handlers(StubModel):
    """A claim model that answers as the handlers did, for every claim on the second
    version's instructions and for half of them on any other."""

    messages: Iterator = Field(default_factory=lambda: iter(()))
    # The instructions each claim was worked on.
    instructed: list = Field(default_factory=list)

    def _generate(self, messages, *args, **kwargs):
        if messages[-1].content != "Record your decision on this claim.":
            reply = priced(AIMessage(content="Looking."), 0.0001)
            return ChatResult(generations=[ChatGeneration(message=reply)])
        system, first = messages[0].content, messages[1].content
        claim_id = first[:-1].split()[-1]
        original, handler = handlers_answer(claim_id)
        self.instructed.append(system)
        # The contents of the documents end the instructions a claim is served.
        right = system.startswith(SECOND) or int(original[-1]) % 2 == 0
        verdict, payout = handler.decision, f"{handler.payout:.2f}"
        if not right:
            verdict = "decline" if verdict == "refer" else "refer"
            payout = "0.00"
        reply = priced(decision_call(decision=verdict, payout=payout), 0.0001)
        return ChatResult(generations=[ChatGeneration(message=reply)])


def handlers_answer(copy_id: str) -> tuple[str, HandlerDecision]:
    """The claim a copy was made from, and the handlers' decision on it."""
    of_copy = (
        select(schema.run_claims.c.original_id, schema.runs.c.set_name)
        .join(schema.runs, schema.runs.c.run_id == schema.run_claims.c.run_id)
        .where(schema.run_claims.c.claim_id == copy_id)
    )
    with engine().connect() as conn:
        original, set_name = conn.execute(of_copy).one()
        decided = answers.decisions(conn, set_name, False)
    return original, next(d for d in decided if d.claim_id == original)


@contextmanager
def a_second(record) -> Iterator[None]:
    """Time every stretch of work as one second, so that no verdict rests on how
    fast the machine happens to be."""
    yield
    record(1000)


def working(
    client: TestClient,
    saver: BaseCheckpointSaver,
    improver: StubModel,
    claims_model: StubModel | None = None,
    stopped: set[str] | None = None,
) -> RoundWork:
    """A service's round work over the test backend, as one just started has it."""
    backend = backend_over(client)
    agent = ClaimAgent(backend, lambda: nullcontext(saver), claims_model)
    dispatcher = Dispatcher(backend, agent.pick_up, Locks(), lambda _: None)
    return RoundWork(
        backend_over(client, ImproverBackend),
        dispatcher.evaluate_in_round,
        lambda: nullcontext(saver),
        (stopped if stopped is not None else set()).__contains__,
        improver,
    )


def fixed_times(monkeypatch) -> None:
    monkeypatch.setattr(claim_agent, "timed", a_second)


def already_scored(client: TestClient) -> None:
    """An earlier round that scored version 1, so the next needs no evaluation."""
    round_id = create_round(client)["round_id"]
    run_planned(client, round_id, "first", 12)
    recorded(client, round_id, "finish", {"reason": "Done."})


def begin(work: RoundWork) -> str:
    round_id = work.open("Dana Whitfield")
    work.begin(round_id)
    return round_id


def route(operation: str, **ids: object) -> str:
    """The backend's path for an operation."""
    return str(app.url_path_for(operation, **ids))


def view(client: TestClient, round_id: str) -> dict:
    return client.get(route("get_round", round_id=round_id)).json()


def stop(client: TestClient, round_id: str) -> None:
    """Dana Whitfield stops a round."""
    path = route("stop_round", round_id=round_id)
    assert client.post(path, headers=signed_in()).is_success


def change_settings(client: TestClient, **changes: object) -> None:
    current = client.get(route("get_settings")).json()["settings"]
    body = {**current, **changes}
    saved = client.put(route("change_settings"), json=body, headers=signed_in())
    assert saved.is_success
