"""The tables, written once for SQLite and Postgres. Money and records are text."""

from sqlalchemy import (
    Boolean,
    Column,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
)

metadata = MetaData()

claims = Table(
    "claims",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("status", Text, nullable=False),
    Column("data", Text, nullable=False),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("thread_id", Text),
    Column("started_at", Text),
    # The evaluation a copy was made for. A claim of the queue has none.
    Column("evaluation_id", Text),
)
policies = Table(
    "policies",
    metadata,
    Column("policy_id", Text, primary_key=True),
    Column("data", Text, nullable=False),
)
customers = Table(
    "customers",
    metadata,
    Column("customer_id", Text, primary_key=True),
    Column("data", Text, nullable=False),
)
decisions = Table(
    "decisions",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("decision", Text, nullable=False),
    Column("payout", Text, nullable=False),
    Column("explanation", Text, nullable=False),
    Column("policy_section", Text, nullable=False),
    # The approval limit as it stood, which the payment rule keeps to.
    Column("approval_limit", Text, nullable=False),
    # Who or what decided, when, and the manual's version, as claims manual
    # section 14 asks, and the payout's calculation as JSON (none unless approved).
    Column("decided_by", Text, nullable=False),
    Column("decided_at", Text, nullable=False),
    Column("manual_version", Text, nullable=False),
    Column("calculation", Text),
)
# The latest payout calculation of each claim's attempt, which an approval must match.
calculations = Table(
    "calculations",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("thread_id", Text, primary_key=True),
    Column("data", Text, nullable=False),
)
payments = Table(
    "payments",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("amount", Text, nullable=False),
)
steps = Table(
    "steps",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("text", Text, nullable=False),
    # The file a lookup came from, as JSON, and who refused a call that was refused.
    Column("source", Text),
    Column("refused_by", Text),
)
documents = Table(
    "documents",
    metadata,
    Column("name", Text, primary_key=True),
    Column("version", Text, nullable=False),
    Column("text", Text, nullable=False),
    # The numbered titles, one to a line.
    Column("contents", Text, nullable=False),
)
payout_rules = Table(
    "payout_rules",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("data", Text, nullable=False),
)
runs = Table(
    "runs",
    metadata,
    # The order runs were made in. A run is known by its run_id.
    Column("number", Integer, primary_key=True, autoincrement=True),
    Column("run_id", Text, nullable=False, unique=True),
    Column("kind", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("agents", Integer, nullable=False),
    Column("model", Text, nullable=False),
    Column("effort", Text, nullable=False),
    # The version of the configuration its claim agents work with.
    Column("version", Integer, nullable=False),
    Column("started_at", Text, nullable=False),
    Column("finished_at", Text),
    Column("summary", Text),
    # The labelled set an evaluation copies, and whether it is only the tiny part.
    Column("set_name", Text),
    Column("tiny", Boolean),
    # The round of improvement an evaluation belongs to, if any.
    Column("round_id", Text),
)
rounds = Table(
    "rounds",
    metadata,
    # The order rounds were made in. A round is known by its round_id.
    Column("number", Integer, primary_key=True, autoincrement=True),
    Column("round_id", Text, nullable=False, unique=True),
    Column("stage", Text, nullable=False),
    Column("started_by", Text, nullable=False),
    Column("started_at", Text, nullable=False),
    Column("finished_at", Text),
    Column("recipe_version", Integer, nullable=False),
    Column("base_version", Integer, nullable=False),
    Column("settings", Text, nullable=False),
    Column("tried_version", Integer),
    Column("kept", Boolean),
    Column("why", Text),
    # The held-out scores the verdict compared.
    Column("before", Text),
    Column("after", Text),
    Column("new_recipe", Integer),
    Column("ending", Text),
)
proposals = Table(
    "proposals",
    metadata,
    Column("round_id", Text, primary_key=True),
    Column("number", Integer, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("instructions", Text),
    Column("model", Text),
    Column("effort", Text),
    Column("recipe", Text),
    Column("based_on", Integer, nullable=False),
    Column("proposed_at", Text, nullable=False),
    Column("approved", Boolean),
    Column("decided_by", Text),
    Column("decided_at", Text),
    Column("rejection", Text),
    Column("saved", Integer),
)
improver_calls = Table(
    "improver_calls",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("round_id", Text, nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Text, nullable=False),
)
handlers = Table(
    "handlers",
    metadata,
    Column("handler_id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("role", Text, nullable=False),
    # Kept in lower case, as a sign-in is matched.
    Column("email", Text, nullable=False, unique=True),
    Column("can_approve_over_limit", Boolean, nullable=False),
)
# One row for each change, holding every setting as the change left it.
settings = Table(
    "settings",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("data", Text, nullable=False),
    Column("changed_by", Text),
    Column("changed_at", Text, nullable=False),
)


def origin() -> list[Column]:
    """Why a version was made, from which one, and by whom."""
    return [
        Column("reason", Text, nullable=False),
        Column("proposed_by", Text),
        Column("approved_by", Text),
        Column("created_at", Text, nullable=False),
        Column("based_on", Integer),
    ]


versions = Table(
    "versions",
    metadata,
    Column("version", Integer, primary_key=True, autoincrement=True),
    Column("instructions", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("effort", Text, nullable=False),
    Column("kept", Boolean),
    *origin(),
)
recipes = Table(
    "recipes",
    metadata,
    Column("version", Integer, primary_key=True, autoincrement=True),
    Column("text", Text, nullable=False),
    *origin(),
)
sign_offs = Table(
    "sign_offs",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("handler_id", Text, nullable=False),
    Column("signed_off_by", Text, nullable=False),
    Column("signed_off_at", Text, nullable=False),
)
model_calls = Table(
    "model_calls",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", Text, nullable=False),
    Column("run_id", Text),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Text, nullable=False),
)
work_times = Table(
    "work_times",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", Text, nullable=False),
    Column("run_id", Text),
    Column("milliseconds", Integer, nullable=False),
)
run_claims = Table(
    "run_claims",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("run_id", Text, nullable=False),
    Column("claim_id", Text, nullable=False),
    # The claim an evaluation's copy was made from.
    Column("original_id", Text),
    UniqueConstraint("run_id", "claim_id"),
)
# The answer key: what evaluations are built from and scored against. Only the
# evaluations read it.
held_out_claims = Table(
    "held_out_claims",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("data", Text, nullable=False),
)
handler_decisions = Table(
    "handler_decisions",
    metadata,
    Column("set_name", Text, primary_key=True),
    Column("claim_id", Text, primary_key=True),
    Column("decision", Text, nullable=False),
    Column("payout", Text, nullable=False),
    Column("tiny", Boolean, nullable=False),
    # Why the handler decided so, and the part of the policy it rests on.
    Column("reason", Text, nullable=False),
    Column("reference", Text, nullable=False),
)
# The judge's grade of a claim of an evaluation. A claim with none was not graded.
grades = Table(
    "grades",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("run_id", Text, nullable=False),
    Column("letter", Text, nullable=False),
    Column("grade", Text, nullable=False),
    Column("same_grounds", Text, nullable=False),
    Column("same_section", Text, nullable=False),
    Column("cost", Text, nullable=False),
)
