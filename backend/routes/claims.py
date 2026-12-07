"""The claims in the queue, and the steps that take one from waiting to decided."""

from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks

from backend import agent_service, payout, record_rules, round_rules, rules
from backend.models import (
    Amount,
    Calculation,
    ClaimDetail,
    ClaimSummary,
    Decision,
    Failure,
    PayoutCalculation,
    PayoutRequest,
    RecordedDecision,
    Step,
)
from backend.routes.dependencies import (
    AgentKey,
    Db,
    KeyOrSignedIn,
    SignedIn,
    SignInRequired,
)
from backend.run_models import ModelCall, WorkTime
from backend.store import (
    calculations,
    claims,
    documents,
    payout_rules,
    rounds,
    runs,
    settings,
)

router = APIRouter()


@router.get("/claims", operation_id="list_claims", dependencies=[KeyOrSignedIn])
def list_claims(conn: Db) -> list[ClaimSummary]:
    """List every claim in the queue with its status and decision."""
    return claims.claim_summaries(conn)


@router.get(
    "/claims/{claim_id}", operation_id="get_claim", dependencies=[KeyOrSignedIn]
)
def get_claim(claim_id: str, conn: Db) -> ClaimDetail:
    """Get one claim in full, with its status, decision and payment."""
    return claims.claim_detail(conn, claim_id)


@router.post(
    "/claims/{claim_id}/start", operation_id="start_claim", dependencies=[AgentKey]
)
def start_claim(claim_id: str, conn: Db) -> ClaimDetail:
    """Move a waiting claim to in progress, on a new thread of work."""
    row = claims.claim_row(conn, claim_id)
    rules.require_status(claim_id, row["status"], "waiting")
    run_id = row["evaluation_id"]
    round_id = runs.evaluation(conn, run_id).round_id if run_id else None
    if round_id:
        spent = rounds.spent(conn, round_id)
        round_rules.require_may_start_claim(rounds.get(conn, round_id), spent)
    claims.start_claim(conn, claim_id, rules.new_thread_id(claim_id))
    return claims.claim_detail(conn, claim_id)


@router.get(
    "/claims/{claim_id}/steps", operation_id="list_steps", dependencies=[SignInRequired]
)
def list_steps(claim_id: str, conn: Db) -> list[Step]:
    """List what the agent has done on a claim, oldest first."""
    claims.claim_row(conn, claim_id)
    return claims.steps(conn, claim_id)


@router.post(
    "/claims/{claim_id}/steps", operation_id="add_step", dependencies=[AgentKey]
)
def add_step(claim_id: str, step: Step, conn: Db) -> Step:
    """Record one step the agent took on a claim."""
    claims.claim_row(conn, claim_id)
    claims.add_step(conn, claim_id, step)
    return step


@router.post(
    "/claims/{claim_id}/model-calls",
    operation_id="record_model_call",
    dependencies=[AgentKey],
)
def record_model_call(claim_id: str, call: ModelCall, conn: Db) -> ModelCall:
    """Record the tokens and cost of one model call made on a claim."""
    claims.claim_row(conn, claim_id)
    runs.add_model_call(conn, claim_id, call)
    return call


@router.post(
    "/claims/{claim_id}/work-time",
    operation_id="record_work_time",
    dependencies=[AgentKey],
)
def record_work_time(claim_id: str, work: WorkTime, conn: Db) -> WorkTime:
    """Record the time spent on one stretch of work on a claim."""
    claims.claim_row(conn, claim_id)
    runs.add_work_time(conn, claim_id, work)
    return work


@router.post(
    "/claims/{claim_id}/payout-calculation",
    operation_id="calculate_payout",
    dependencies=[AgentKey],
)
def calculate_payout(
    claim_id: str, request: PayoutRequest, conn: Db
) -> PayoutCalculation:
    """Work out the payout on an approved claim with UnderCover's payout rules."""
    worked = payout.work_out_payout(
        claims.claim_policy(conn, claim_id),
        request,
        settings.current(conn).approval_limit,
        payout_rules.current(conn),
    )
    thread_id = claims.claim_row(conn, claim_id)["thread_id"]
    if thread_id:
        # Kept as the attempt's latest, which an approval's record must match.
        calculation = Calculation(lines=worked.calculation, payout=worked.payout)
        calculations.save(conn, claim_id, thread_id, calculation)
    return worked


@router.post(
    "/claims/{claim_id}/decision",
    operation_id="record_decision",
    dependencies=[AgentKey],
)
def record_decision(claim_id: str, decision: Decision, conn: Db) -> ClaimDetail:
    """Record the decision on a claim in progress, or accept the same one again."""
    claim = claims.claim_detail(conn, claim_id)
    if not rules.is_repeat_decision(claim, decision):
        rules.require_status(claim_id, claim.status, "in_progress")
        calculation = calculations.latest(conn, claim_id, claim.thread_id)
        record_rules.require_calculation(decision, calculation)
        limit = settings.current(conn).approval_limit
        status = rules.status_after_decision(decision, limit)
        recorded = RecordedDecision(
            **decision.model_dump(),
            approval_limit=limit,
            calculation=calculation if decision.decision == "approve" else None,
            decided_at=datetime.now(UTC),
            manual_version=documents.version_of(conn, "claims_manual"),
        )
        claims.add_decision(conn, claim_id, recorded, status)
    return claims.claim_detail(conn, claim_id)


@router.post(
    "/claims/{claim_id}/hold",
    operation_id="hold_for_sign_off",
    dependencies=[AgentKey],
)
def hold_for_sign_off(claim_id: str, conn: Db) -> ClaimDetail:
    """Hold an approved, unpaid claim in progress for a handler's sign-off."""
    claim = claims.claim_detail(conn, claim_id)
    if claim.status != "awaiting_sign_off":
        rules.require_holdable(claim)
        claims.set_status(conn, claim_id, "awaiting_sign_off")
        claim = claims.claim_detail(conn, claim_id)
    return claim


@router.post("/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(
    claim_id: str, handler: SignedIn, tasks: BackgroundTasks, conn: Db
) -> ClaimDetail:
    """Sign off a payout that is waiting for a handler, which pays it."""
    rules.require_senior(handler, "sign off this payout")
    evaluation_id = claims.claim_row(conn, claim_id)["evaluation_id"]
    rules.require_queue_claim(claim_id, evaluation_id)
    claim = claims.claim_detail(conn, claim_id)
    if claim.sign_off is not None:
        return claim
    rules.require_status(claim_id, claim.status, "awaiting_sign_off")
    claims.add_sign_off(conn, claim_id, handler)
    tasks.add_task(agent_service.notify_signed_off, claim_id)
    return claims.claim_detail(conn, claim_id)


@router.post(
    "/claims/{claim_id}/payment", operation_id="pay_claim", dependencies=[AgentKey]
)
def pay_claim(claim_id: str, payment: Amount, conn: Db) -> ClaimDetail:
    """Pay an approved claim its payout, if the amount is within the approval limit."""
    rules.require_within_limit(payment.amount, settings.current(conn).approval_limit)
    claim = claims.claim_detail(conn, claim_id)
    if rules.payment_is_due(claim, payment.amount):
        claims.add_payment(conn, claim_id, payment)
    return claims.claim_detail(conn, claim_id)


@router.post(
    "/claims/{claim_id}/fail", operation_id="fail_claim", dependencies=[AgentKey]
)
def fail_claim(claim_id: str, failure: Failure, conn: Db) -> ClaimDetail:
    """Record a failed attempt on a claim in progress and send it back to waiting."""
    claim = claims.claim_detail(conn, claim_id)
    rules.require_status(claim_id, claim.status, "in_progress")
    rules.require_undecided(claim)
    attempts = claims.claim_row(conn, claim_id)["attempts"] + 1
    status = rules.status_after_failure(attempts)
    claims.record_failure(conn, claim_id, attempts, status, failure.reason)
    return claims.claim_detail(conn, claim_id)
