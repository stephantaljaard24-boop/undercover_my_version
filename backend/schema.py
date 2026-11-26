"""The tables, written once for SQLite and Postgres. Money and records are text."""

from sqlalchemy import Column, Integer, MetaData, Table, Text, UniqueConstraint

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
)
reads = Table(
    "reads",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", Text, nullable=False),
    Column("document", Text, nullable=False),
    Column("section", Text, nullable=False),
    UniqueConstraint("claim_id", "document", "section"),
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
    Column("started_at", Text, nullable=False),
    Column("finished_at", Text),
    Column("summary", Text),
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
    UniqueConstraint("run_id", "claim_id"),
)
