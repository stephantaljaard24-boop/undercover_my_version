# UnderCover Claims Agent

[![CI](https://github.com/stephantaljaard24-boop/undercover_my_version/actions/workflows/ci.yml/badge.svg?branch=week1day3-stephant)](https://github.com/stephantaljaard24-boop/undercover_my_version/actions/workflows/ci.yml)

An agentic claims platform for **UnderCover**, a fictional travel insurer, built by **Stephan Taljaard** Oct–Dec 2026 as the capstone of Ed Donner's course *AI FDE: The Forward Deployed Engineer & Agentic AI Architect*.

The course provided the brief for each stage and the starter repository. Everything on this branch (`week1day3-stephant`) is my own build: 58 commits, worked through with coding agents, one stage brief at a time. The course's original README is in [COURSE_README.md](COURSE_README.md).

![An alien in disguise joins a line of travelers](assets/undercover.jpg)

## What it does

Claims arrive in a queue. AI agents read each claim, check it against the policy and the claims manual, work out the payout and approve, decline or refer it. Claim handlers supervise everything from a dashboard and sign off any payout above the approval limit.

## Highlights

- **Claim agent as a LangGraph graph.** It saves its progress in Postgres after every step and pauses for a human sign-off on payouts over the limit. If it is stopped, it picks up the claim where it left off.
- **Swarm dispatcher.** Works up to 25 claims in parallel, retries when the model is busy, and records the cost and time of every claim.
- **Evaluations and an LLM judge.** Labelled claim sets are scored on decision accuracy, payout accuracy, the cost of mistakes, and cost and time per claim. A judge model grades each explanation, and the results feed a scoreboard.
- **Self-improvement loop.** An improver agent proposes new versions of the claim agent's instructions and model. A handler approves each proposal, and a version is kept only if it beats the current one on the held-out set within a budget.
- **Security.** An API key for the agent's side, role checks on every route, and a screening model that refers any claim with hidden instructions before the claim agent sees it.
- **Context layer over MCP.** A FastMCP server serves the data dictionary, plans, claim rules, policy wording and claims manual, with the source of every answer.
- **AWS Bedrock AgentCore.** Tool calls go through an AgentCore Gateway, and customer history is kept in AgentCore Memory.
- **Audit trail.** Each decision records its payout calculation, who made it, when and under which version of the manual (claims manual section 14). Every claim is traced in Langfuse.

## Architecture

| Part | Stack |
|---|---|
| `backend/` | FastAPI and SQLAlchemy Core on SQLite or Supabase Postgres; Supabase Auth for handlers; Mangum entry point for AWS Lambda |
| `agent/` | LangGraph claim agent, dispatcher, improver and a small FastAPI service; models through OpenRouter |
| `context/` | FastMCP context layer, also packaged as its own Lambda function |
| `dashboard/` | React and TypeScript (Vite): claims queue, claim pages with every step, sign-off, scoreboard, improvement rounds and settings |
| Tests | pytest, Vitest and Playwright end-to-end tests (`npm run check`) |

## Deployment

The backend and the context layer were deployed to AWS Lambda behind Function URLs, with the AgentCore Gateway and Memory in front of the agent's tools. The AWS resources were torn down after the project ended to avoid running costs. The setup is described in [docs/TECH_STACK.md](docs/TECH_STACK.md#deployment).

## Run it locally

```bash
uv sync && npm install
                        # create .env with the variables listed in docs/TECH_STACK.md
npm run seed            # load the 26 sample claims
npm run dev             # backend :8000, dashboard :5173, agent service :8002, context layer :8006
```

You need an `OPENROUTER_API_KEY` (set `MODEL_NAME=openrouter/free` for a free model), a `DATABASE_URL` for Supabase, the Supabase project settings for sign-in, and an `UNDERCOVER_API_KEY` of at least 32 characters. [docs/STATUS.md](docs/STATUS.md) has the full details.

## Documentation

- [docs/SPEC.md](docs/SPEC.md): what the product does
- [docs/STATUS.md](docs/STATUS.md): what is built and how to run it
- [docs/TECH_STACK.md](docs/TECH_STACK.md): stack, settings and deployment
- `docs/PLAN_*.md`: the build plan for each stage (harness, durable state, swarm, improvement loop, security, context)

## Contact

Stephan Taljaard: [linkedin.com/in/stephan.taljaard](https://www.linkedin.com/in/stephan.taljaard) · [stephantaljaard.com](https://stephantaljaard.com)
