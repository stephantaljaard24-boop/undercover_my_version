"""The queries for claims, what is recorded on them, and the records behind them."""

import json
from datetime import UTC, datetime

from sqlalchemy import (
    Connection,
    Executable,
    RowMapping,
    Select,
    exists,
    insert,
    literal,
    select,
    update,
)

from backend import schema
from backend.models import (
    Amount,
    Claim,
    ClaimDetail,
    ClaimSummary,
    Customer,
    Handler,
    Payment,
    Policy,
    RecordedDecision,
    SectionRef,
    SignOff,
    Status,
    Step,
)
from backend.run_models import Copy
from backend.schema import claims, customers, decisions, payments, policies, sign_offs
from backend.store.statements import found, one, write


def of_claim(table, claim_id: str) -> Select:
    """Select a claim's one row from a table keyed by claim id."""
    return select(table).where(table.c.claim_id == claim_id)


def claim_status(claim_id: str, **values: object):
    return update(claims).where(claims.c.claim_id == claim_id).values(**values)


def claim_row(conn: Connection, claim_id: str) -> RowMapping:
    """Return a claim's row (status, attempts, thread and data), or raise a 404."""
    return found(one(conn, of_claim(claims, claim_id)), claim_id)


def set_status(conn: Connection, claim_id: str, status: Status) -> None:
    write(conn, claim_status(claim_id, status=status))


def start_claim(conn: Connection, claim_id: str, thread_id: str) -> None:
    """Move the claim to in progress, on a new thread, and note when."""
    values = {"thread_id": thread_id, "started_at": datetime.now(UTC).isoformat()}
    write(conn, claim_status(claim_id, status="in_progress", **values))


def claim_detail(conn: Connection, claim_id: str) -> ClaimDetail:
    """A claim with its decision, payment and sign-off, read in one query."""
    parts = {"decision": decisions, "payment": payments, "sign_off": sign_offs}
    columns = [
        column.label(f"{name}__{column.name}")
        for name, table in parts.items()
        for column in table.c
    ]
    source = claims
    for table in parts.values():
        source = source.outerjoin(table, table.c.claim_id == claims.c.claim_id)
    query = select(claims, *columns).select_from(source)
    row = found(one(conn, query.where(claims.c.claim_id == claim_id)), claim_id)

    def part(name: str) -> dict[str, object] | None:
        prefix = f"{name}__"
        values = {
            str(key).removeprefix(prefix): value
            for key, value in row.items()
            if str(key).startswith(prefix)
        }
        return values if values["claim_id"] is not None else None

    decision, payment, signed = (part(name) for name in parts)
    sign_off = SignOff.model_validate(signed) if signed else None
    signer = sign_off.model_dump(exclude={"handler_id"}) if sign_off else {}
    return ClaimDetail(
        **dict(Claim(**json.loads(row["data"]))),
        status=row["status"],
        thread_id=row["thread_id"],
        decision=RecordedDecision.model_validate(decision) if decision else None,
        sign_off=sign_off,
        payment=Payment.model_validate({**payment, **signer}) if payment else None,
    )


def queue_records(conn: Connection, claim_ids: list[str]) -> dict[str, str]:
    """The records of claims of the queue, by claim id."""
    query = select(claims.c.claim_id, claims.c.data).where(
        claims.c.claim_id.in_(claim_ids), claims.c.evaluation_id.is_(None)
    )
    return {row.claim_id: row.data for row in conn.execute(query)}


def insert_copies(run_id: str, copies: list[Copy]) -> Executable:
    """Add an evaluation's copies, waiting and marked as its own."""
    return insert(claims).values(
        [
            {
                "claim_id": copy.claim_id,
                "data": copy.data,
                "status": "waiting",
                "evaluation_id": run_id,
            }
            for copy in copies
        ]
    )


def claim_summaries(conn: Connection) -> list[ClaimSummary]:
    """Every claim in the queue, with its customer's name and its decision."""
    names = {
        row["customer_id"]: json.loads(row["data"])["name"]
        for row in conn.execute(select(customers)).mappings()
    }
    rows = conn.execute(
        select(claims.c.status, claims.c.data, decisions.c.decision, decisions.c.payout)
        .select_from(
            claims.outerjoin(decisions, decisions.c.claim_id == claims.c.claim_id)
        )
        .where(claims.c.evaluation_id.is_(None))
        .order_by(claims.c.claim_id)
    ).mappings()
    summaries = []
    for row in rows:
        claim = Claim(**json.loads(row["data"]))
        summaries.append(
            ClaimSummary(
                **claim.model_dump(include=set(ClaimSummary.model_fields)),
                customer_name=names[claim.customer_id],
                status=row["status"],
                decision=row["decision"],
                payout=row["payout"],
            )
        )
    return summaries


def policy(conn: Connection, policy_id: str) -> Policy:
    query = select(policies.c.data).where(policies.c.policy_id == policy_id)
    return Policy(**json.loads(found(conn.execute(query).first(), policy_id)[0]))


def claim_policy(conn: Connection, claim_id: str) -> Policy:
    """The policy a claim is made under."""
    claim = Claim(**json.loads(claim_row(conn, claim_id)["data"]))
    return policy(conn, claim.policy_id)


def customer(conn: Connection, customer_id: str) -> Customer:
    query = select(customers.c.data).where(customers.c.customer_id == customer_id)
    return Customer(**json.loads(found(conn.execute(query).first(), customer_id)[0]))


def steps(conn: Connection, claim_id: str) -> list[Step]:
    """The steps taken on a claim, oldest first."""
    query = of_claim(schema.steps, claim_id).order_by(schema.steps.c.id)
    return [Step(**row) for row in conn.execute(query).mappings()]


def add_step(conn: Connection, claim_id: str, step: Step) -> None:
    write(
        conn,
        insert(schema.steps).values(claim_id=claim_id, **step.model_dump()),
    )


def add_decision(
    conn: Connection, claim_id: str, decision: RecordedDecision, status: Status
) -> None:
    """Store a decision and move the claim to the status that follows it."""
    values = {**decision.model_dump(mode="json"), "claim_id": claim_id}
    write(
        conn, insert(decisions).values(**values), claim_status(claim_id, status=status)
    )


def add_payment(conn: Connection, claim_id: str, payment: Amount) -> None:
    """Store a payment, which ends the claim's work."""
    values = {"claim_id": claim_id, "amount": str(payment.amount)}
    write(
        conn,
        insert(payments).values(**values),
        claim_status(claim_id, status="decided"),
    )


def add_sign_off(conn: Connection, claim_id: str, handler: Handler) -> None:
    """Store a handler's sign-off and the payment of the payout it allows, which
    decides the claim."""
    values = {
        "claim_id": claim_id,
        "handler_id": handler.handler_id,
        "signed_off_by": handler.name,
        "signed_off_at": datetime.now(UTC).isoformat(),
    }
    write(
        conn,
        insert(sign_offs).values(**values),
        insert(payments).from_select(
            ["claim_id", "amount"],
            select(decisions.c.claim_id, decisions.c.payout).where(
                decisions.c.claim_id == claim_id
            ),
        ),
        claim_status(claim_id, status="decided"),
    )


def record_failure(
    conn: Connection, claim_id: str, attempts: int, status: Status, reason: str
) -> None:
    """Store a failed attempt: the new status and count, and an error step."""
    error = f"Attempt {attempts} failed: {reason}"
    write(
        conn,
        claim_status(claim_id, status=status, attempts=attempts),
        insert(schema.steps).values(claim_id=claim_id, kind="error", text=error),
    )


def add_read(conn: Connection, claim_id: str, ref: SectionRef) -> None:
    """Record that a section was read on a claim, once."""
    reads = schema.reads
    already = exists().where(
        reads.c.claim_id == claim_id,
        reads.c.document == ref.document,
        reads.c.section == ref.section,
    )
    new = select(literal(claim_id), literal(ref.document), literal(ref.section)).where(
        ~already
    )
    write(conn, insert(reads).from_select(["claim_id", "document", "section"], new))


def reads(conn: Connection, claim_id: str) -> list[SectionRef]:
    """The sections read on a claim, in the order first read."""
    query = of_claim(schema.reads, claim_id).order_by(schema.reads.c.id)
    return [SectionRef(**row) for row in conn.execute(query).mappings()]
