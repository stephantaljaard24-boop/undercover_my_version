"""The UnderCover backend as the claim agent and the dispatcher see it. No operation
of it reads a score or a handler's decision."""

from agent.harness.model import Usage
from agent.undercover.backend_connection import BackendConnection, Refused, part
from agent.undercover.records import (
    Benefit,
    Claim,
    Configuration,
    NewEvaluation,
    PayoutCalculation,
    PayoutLine,
    QueuedClaim,
    RunStart,
    Source,
    StartedClaim,
)
from agent.undercover.tool_route import as_text

__all__ = ["Backend", "Refused"]


class Backend(BackendConnection):
    """Asks the UnderCover backend for what the agent needs, in the product's terms."""

    def claim(self, claim_id: str) -> Claim:
        return Claim.model_validate_json(self.claim_text(claim_id))

    def claim_text(self, claim_id: str) -> str:
        """The claim in full, laid out as every route gives it."""
        return as_text(self._send("GET", f"/api/claims/{part(claim_id)}").text)

    def queue(self) -> list[QueuedClaim]:
        """Every claim in the queue."""
        claims = self._send("GET", "/api/claims").json()
        return [QueuedClaim(**claim) for claim in claims]

    def policy_text(self, policy_id: str) -> str:
        return self._send("GET", f"/api/policies/{part(policy_id)}").text

    def customer_text(self, customer_id: str) -> str:
        return self._send("GET", f"/api/customers/{part(customer_id)}").text

    def start_claim(self, claim_id: str) -> StartedClaim:
        response = self._send("POST", f"/api/claims/{part(claim_id)}/start")
        return StartedClaim(**response.json())

    def fail_claim(self, claim_id: str, reason: str) -> Claim:
        body = {"reason": reason}
        return Claim(
            **self._send("POST", f"/api/claims/{part(claim_id)}/fail", body).json()
        )

    def record_decision(
        self,
        claim_id: str,
        decision: str,
        payout: str,
        explanation: str,
        policy_section: str,
    ) -> Claim:
        body = {
            "decision": decision,
            "payout": payout,
            "explanation": explanation,
            "policy_section": policy_section,
        }
        response = self._send("POST", f"/api/claims/{part(claim_id)}/decision", body)
        return Claim(**response.json())

    def calculate_payout(
        self,
        claim_id: str,
        benefit: Benefit,
        lines: list[PayoutLine],
        paid_by_others: str,
    ) -> PayoutCalculation:
        """Work out the payout on an approved claim with the backend's payout rules."""
        body = {
            "benefit": benefit,
            "lines": [line.model_dump() for line in lines],
            "paid_by_others": paid_by_others,
        }
        response = self._send(
            "POST", f"/api/claims/{part(claim_id)}/payout-calculation", body
        )
        return PayoutCalculation(**response.json())

    def pay(self, claim_id: str, amount: str) -> Claim:
        body = {"amount": amount}
        return Claim(
            **self._send("POST", f"/api/claims/{part(claim_id)}/payment", body).json()
        )

    def hold_for_sign_off(self, claim_id: str) -> Claim:
        """Hold an approved, unpaid claim for a handler's sign-off."""
        response = self._send("POST", f"/api/claims/{part(claim_id)}/hold")
        return Claim(**response.json())

    def add_step(
        self,
        claim_id: str,
        kind: str,
        text: str,
        source: Source | None = None,
        refused_by: str | None = None,
    ) -> None:
        body = {
            "kind": kind,
            "text": text,
            "source": source.model_dump() if source else None,
            "refused_by": refused_by,
        }
        self._send("POST", f"/api/claims/{part(claim_id)}/steps", body)

    def record_model_call(
        self, claim_id: str, run_id: str | None, usage: Usage
    ) -> None:
        """Record what one model call on a claim used, under its run if it has one."""
        body = {
            "run_id": run_id,
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cost": str(usage.cost),
        }
        self._send("POST", f"/api/claims/{part(claim_id)}/model-calls", body)

    def record_work_time(
        self, claim_id: str, run_id: str | None, milliseconds: int
    ) -> None:
        """Record one stretch of work on a claim, under its run if it has one."""
        body = {"run_id": run_id, "milliseconds": milliseconds}
        self._send("POST", f"/api/claims/{part(claim_id)}/work-time", body)

    def configuration(self, run_id: str | None) -> Configuration:
        """What a run's claim agents work with, or outside a run, the current one."""
        path = (
            "/api/configurations/current"
            if run_id is None
            else f"/api/runs/{part(run_id)}/configuration"
        )
        return Configuration(**self._send("GET", path).json())

    def create_dispatch(self, start: RunStart) -> str:
        """Record a new dispatch that is running, and return its id."""
        response = self._send("POST", "/api/runs/dispatches", start.model_dump())
        return response.json()["run_id"]

    def create_evaluation(
        self, set_name: str, tiny: bool, start: RunStart, round_id: str | None = None
    ) -> NewEvaluation:
        """Record a new evaluation of a set, which makes its own copies of it, for a
        round of improvement if one is given."""
        body = {
            **start.model_dump(),
            "set_name": set_name,
            "tiny": tiny,
            "round_id": round_id,
        }
        response = self._send("POST", "/api/runs/evaluations", body)
        return NewEvaluation(**response.json())

    def set_run_claims(self, run_id: str, claim_ids: list[str]) -> None:
        """Record the claims a run is to work, in their order."""
        body = {"claim_ids": claim_ids}
        self._send("PUT", f"/api/runs/{part(run_id)}/claims", body)

    def finish_run(self, run_id: str) -> None:
        """Finish a run, and have its summary made from the records."""
        self._send("POST", f"/api/runs/{part(run_id)}/finish")

    def stop_running_runs(self) -> None:
        """Mark any run still recorded as running as stopped."""
        self._send("POST", "/api/runs/stop-running")
