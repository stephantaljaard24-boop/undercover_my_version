"""The UnderCover backend as the agent sees it. Only this module knows its address."""

import os
from types import TracebackType
from typing import Self
from urllib.parse import quote

import httpx
from langchain_core.tools import ToolException

from agent.harness.model import Usage
from agent.undercover.records import (
    Benefit,
    Claim,
    Configuration,
    NewEvaluation,
    PayoutCalculation,
    PayoutLine,
    QueuedClaim,
    RunStart,
    StartedClaim,
)


class Refused(ToolException):
    """The backend turned a request down, and said why."""

    def __init__(self, status_code: int, reason: str):
        super().__init__(f"Refused ({status_code}): {reason}")
        self.status_code = status_code
        self.reason = reason


# A request may wait its turn for a database connection behind many others.
TIMEOUT = 90


def part(value: str) -> str:
    """An id as one part of a path, so that no id can reach another address.

    A model chooses these ids. The server reads an encoded slash as a slash, so an
    id that holds one is refused here, as an id that nothing has.
    """
    if "/" in value or value in {".", ".."}:
        raise Refused(404, f"{value} not found")
    return quote(value, safe="")


class Backend:
    """Asks the UnderCover backend for what the agent needs, in the product's terms."""

    def __init__(self, client: httpx.Client):
        self.client = client

    @classmethod
    def connect(cls) -> Self:
        """Connect to the backend at BACKEND_URL, or on this machine at port 8000."""
        # Not "localhost", which Windows can take two seconds to connect to.
        url = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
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
        """Send a request. A refusal raises Refused and any other failure raises."""
        response = self.client.request(method, path, json=body)
        if response.is_client_error:
            detail = response.json().get("detail", response.text)
            raise Refused(response.status_code, str(detail))
        response.raise_for_status()
        return response

    def claim(self, claim_id: str) -> Claim:
        return Claim.model_validate_json(self.claim_text(claim_id))

    def claim_text(self, claim_id: str) -> str:
        """The claim in full, as the backend sends it."""
        return self._send("GET", f"/api/claims/{part(claim_id)}").text

    def queue(self) -> list[QueuedClaim]:
        """Every claim in the queue."""
        claims = self._send("GET", "/api/claims").json()
        return [QueuedClaim(**claim) for claim in claims]

    def policy_text(self, policy_id: str) -> str:
        return self._send("GET", f"/api/policies/{part(policy_id)}").text

    def customer_text(self, customer_id: str) -> str:
        return self._send("GET", f"/api/customers/{part(customer_id)}").text

    def contents(self, document: str) -> str:
        """The numbered sections of the policy wording or the claims manual."""
        return self._send("GET", f"/api/documents/{part(document)}/contents").text

    def read_section(self, claim_id: str, document: str, section: str) -> str:
        """One section of a document, which the backend records as read on the claim."""
        body = {"document": document, "section": section}
        return self._send("POST", f"/api/claims/{part(claim_id)}/reads", body).text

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

    def add_step(self, claim_id: str, kind: str, text: str) -> None:
        self._send(
            "POST", f"/api/claims/{part(claim_id)}/steps", {"kind": kind, "text": text}
        )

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
        self, set_name: str, tiny: bool, start: RunStart
    ) -> NewEvaluation:
        """Record a new evaluation of a set, which makes its own copies of it."""
        body = {**start.model_dump(), "set_name": set_name, "tiny": tiny}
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
