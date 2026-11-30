"""The UnderCover backend as the improver sees it: rounds of improvement. Only the
improver's modules import it, and no operation of it changes the settings, the
models allowed, the evaluation sets or the judge."""

from typing import Literal

from agent.harness.model import Usage
from agent.undercover.backend_connection import BackendConnection, part
from agent.undercover.improver_records import (
    Plan,
    ProposedChange,
    ProposedRecipe,
    RoundState,
    Saved,
    Verdict,
)

ROUNDS = "/api/runs/rounds"


class ImproverBackend(BackendConnection):
    """Records a round's state, and reads what the improver works from."""

    def _round(self, round_id: str, rest: str = "") -> str:
        return f"{ROUNDS}/{part(round_id)}{rest}"

    def _record(self, round_id: str, rest: str, body: object = None) -> object:
        return self._send("POST", self._round(round_id, rest), body).json()

    def instructions(self) -> str:
        """The instructions around the recipe."""
        return self._send("GET", "/api/instructions/improver").text

    def create_round(self, handler: str) -> RoundState:
        response = self._send("POST", ROUNDS, {"handler": handler})
        return RoundState(**response.json())

    def round_state(self, round_id: str) -> RoundState:
        return RoundState(**self._send("GET", self._round(round_id)).json())

    def results_text(self, round_id: str) -> str:
        """What the improver reads, as the backend sends it."""
        return self._send("GET", self._round(round_id, "/results")).text

    def set_improving(self, round_id: str) -> None:
        self._record(round_id, "/stage", {"stage": "improving"})

    def plan(self, round_id: str, purpose: Literal["first", "version"]) -> Plan:
        """The evaluations to run next, if the round can afford them."""
        response = self._send(
            "POST", self._round(round_id, "/plan"), {"purpose": purpose}
        )
        return Plan(**response.json())

    def propose(self, round_id: str, proposed: ProposedChange | ProposedRecipe) -> None:
        """Record a proposal, which then waits for a handler."""
        kind = "change" if isinstance(proposed, ProposedChange) else "recipe"
        self._record(round_id, f"/proposals/{kind}", proposed.model_dump())

    def record_proposal_decision(
        self, round_id: str, number: int, decision: dict[str, object]
    ) -> None:
        """Record a handler's decision: approved, the handler and the reason."""
        path = f"/proposals/{number:d}/decision"
        self._record(round_id, path, decision)

    def save_version(self, round_id: str) -> Saved:
        """Save the version of the change a handler approved."""
        response = self._send("POST", self._round(round_id, "/version"))
        return Saved(**response.json())

    def save_recipe(self, round_id: str) -> Saved:
        response = self._send("POST", self._round(round_id, "/recipe"))
        return Saved(**response.json())

    def verdict(self, round_id: str) -> Verdict:
        """Have the backend keep or roll back the version just evaluated."""
        response = self._send("POST", self._round(round_id, "/verdict"))
        return Verdict(**response.json())

    def record_improver_call(self, round_id: str, usage: Usage) -> None:
        body = {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cost": str(usage.cost),
        }
        self._record(round_id, "/model-calls", body)

    def finish(self, round_id: str, reason: str) -> None:
        self._record(round_id, "/finish", {"reason": reason})

    def stop(self, round_id: str, reason: str) -> None:
        """Stop a round whose work failed."""
        self._record(round_id, "/stop", {"reason": reason})

    def stop_unfinished(self) -> None:
        """Stop any round that a restart cut off."""
        self._send("POST", f"{ROUNDS}/stop-unfinished")
