# Plan: a swarm of claim agents and a scoreboard

This build replaces the queue agent with a dispatcher that works many claims at once, lets a handler start it from the dashboard, records what every claim costs and how long it takes, and adds evaluations with a scoreboard. It works from `docs/SWARM.md`, in five build phases and a review, each building on the last.

SIDENOTE (from the brief): For consistency with the course, please read `labs/week2day4.ipynb` and build the dispatcher in the same style as the lab. Where the lab and this brief differ, follow the brief. Include this sidenote in your plan too.

I read the lab. The dispatcher follows it: a LangGraph graph with no model, a `TypedDict` state with an `operator.add` reducer for what comes back, a `list_claims` node, a conditional edge that returns one `Send` for each claim, a `work_claim` node with a `RetryPolicy`, and `max_concurrency` set to N. Where the brief or the product's standards differ from the lab, I follow them:

| The lab | The product |
|---|---|
| `list_claims` reads a file | It asks the backend: queue claims in progress and waiting, oldest submitted first, or an evaluation's copies |
| `work_claim` runs the agent inside the node | The node calls one harness function, which carries on or starts the claim on its own thread, outside the dispatcher's graph |
| `RetryPolicy(max_attempts=3)` retries any error | It retries only a rate limit or a timeout, with an `error_handler`; any other error fails the claim, which is tried once more |
| Results are gathered in the state and scored in the notebook, with floats | The backend records everything as it happens and scores in `Decimal` |
| One trace for the whole swarm | A session and a trace for each claim, tagged with the run's id |
| The assignment adds a `score_run` node and a checkpointer to the dispatcher | The backend scores, and the dispatcher saves nothing |

## Open questions and assumptions

### Please check these

Each has a default, so "implement the plan" accepts them all.

1. **LangGraph needs an upgrade, from 1.2.12 to 1.2.24.** In the installed version a node's `error_handler` works only when one task is running. With two or more `Send` tasks the handler runs and the others finish, then `invoke` raises the handled error anyway, so one busy claim would end the dispatch in an error. I reproduced this, and the same script returns normally on 1.2.24. I will add `langgraph>=1.2.24` to `pyproject.toml`. The labs share the environment and get the newer version too.
2. **`backend/store.py` becomes a package, `backend/store/`.** It is at 290 of its 300 lines and gains runs, usage and the answer key. `CODE_STANDARDS` 9 and the layout test name the file, so both change to name the folder.
3. **`CODE_STANDARDS` "rules 10 and 13".** The file has 12 rules. I will extend rule 10 with the dispatcher (the "four parts" are the harness, the product, the command line and the service) and add a rule 13 on the answer key: the handlers' decisions and the held-out claims are read only to build and score evaluations, and nothing in `agent/` asks for them. Rule 9 changes as in point 2. If you meant a different rule 13, tell me.
4. **A hard kill loses some time.** Each model call is recorded as it happens. Working time is recorded when a stretch of work ends, whether it succeeds, fails or pauses, so `kill -9` loses the unfinished stretch of the claims then in hand. Recording after every step instead would keep it, at about 25 more backend requests for each claim, which works against the speed at N=25.
5. **25 at once may be slower for each claim.** I measured 35 ms for one database round trip from this machine, and 25 claim agents share 4 backend connections and 4 checkpoint connections. Phase 2 cuts the waste I found, and Phase 5 measures the rest and reports where the time goes. I won't raise the limit of 4.
6. **How the model is retried.** Each call gets a 60 second timeout and the OpenAI client's own retries are turned off, so there are two layers: the claim graph's 3 quick tries, unchanged, then the dispatcher's 4 tries with waits of about 10, 20 and 40 seconds. Without a timeout a hung call can take 10 minutes to surface.
7. **No extra model run.** The brief's live runs stand in for the one-claim `openrouter/free` check in `PROCESS.md`. The risk: the product forces a tool choice with reasoning effort, which the lab never tried on GPT-6 Luna, and it would first show in Phase 5. If you like, I can add one claim on a local backend at the end of Phase 1, for under a cent.

### Assumed

- **Where the brief and this code differ.** `backend/agent_client.py` is renamed `agent_service.py`, the name the brief uses. `dev:agent` has no reloader here, so one process listens on port 8002, and killing it makes `npm run dev` stop the others. There is no `e2e/run.spec.ts` yet, so I add it.
- **Runs.** A run is a dispatch or an evaluation. Its id is text, such as `dispatch-3f9a1c2e`, so its Langfuse tag is the id itself and stays unique across reseeds.
- **The "to-do table"** here is a column of the `runs` table, which is replaced. Seeding Supabase drops the whole schema, so the old shape goes.
- **Time** is what the claim agent spends working. It leaves out a wait for a sign-off and the dispatcher's waits between tries; the run's own time includes both. A claim waiting out a rate limit still holds one of the N places.
- **Model cost** is stored exactly as a `Decimal`. The API sends it as a dollar string to six places and the dashboard shows that text, because whole cents would show most claims as $0.00. No number holds it in TypeScript.
- **The summary** is built when the dispatch finishes and stays as it was then, even if a claim is signed off later. It also lists any claim still waiting, which only an unexpected error can cause.
- **A stopped run** shows its cost but no run time. A stopped evaluation shows its measures, with undecided claims as referrals. A running one shows none yet.
- **Measures.** Decision accuracy, accuracy, cost of mistakes and straight-through as in the lab. Cost per claim is the run's model cost over its claims, time per claim the mean working time, and run time start to finish.
- **A copy's id** is opaque, such as `CLM-7be04d21`, so the agent can't work out the original. The claim itself looks the same for a copy and a queue claim; the dashboard asks a separate operation whether it is a copy.
- **A claim's lock.** In the service, a dispatch and a resume never work one claim at the same time. `uv run -m agent CLM-1001` is another process, so don't run it during a dispatch. The backend still stops a second decision or payment.
- **The command line** prints that the claim is still in progress when the model is busy, and the next try carries it on.
- **Three problems I found** are fixed along the way: `localhost` costs about 2 seconds for each new connection on this machine (15 to 50 ms with `127.0.0.1`); the agent's 10 second backend timeout would fail claims that are only queuing for a database connection; and an id such as `../evaluations/x` passed to a claim tool reaches another URL, which would expose the answer key once the scoreboard exists.
- **Supabase.** Port 5432 on the session pooler now answers from this machine, which it didn't during the last build, so Phase 5 can run. That plan's unticked live checks stay as they are.
- **Databases.** The new tables need a reseed: `uv run -m backend.seed` for SQLite, and the one `npm run seed` in Phase 5 for Supabase. Stop any running `npm run dev` before the build, because its reloader would run new code on the old tables.
- **Page checks** in Phases 1 to 4 use a local SQLite backend on its own ports, with states played through the API, so they call no model and don't touch Supabase.
- **Commits** include only each phase's files, by path. Your staged `docs/HARNESS.md`, the edited notebook, the moved brief and the untracked files stay as they are.
- **Not built:** stopping a run from the dashboard, a history of past dispatches, rejecting a payout, sign-in, and anything for a later day.

## Layout

Imports point one way: `__main__.py` and `service.py`, then `dispatcher.py`, then `undercover/`, then `harness/`.

Agent (`agent/`):

| Module | Its one job | Imports | Why |
|---|---|---|---|
| `dispatcher.py` (new) | Runs one dispatch or evaluation: lists its claims, works up to N at once, waits out a busy model, tries a failed claim once more and records the run | `harness`, `undercover/backend`, `undercover/records` | The brief's fifth part. It never imports the claim agent |
| `harness/handoff.py` (new) | Hands one item to an agent, outside the caller's graph, with the run it belongs to | `contextvars` | The one place the dispatcher touches the claim agent, so it can later point at the cloud. A fresh context gives each claim a trace of its own |
| `harness/locks.py` (new) | One piece of work at a time on each item | `threading` | Replaces `limits.py`, whose cap and single lock belonged to the queue agent |
| `harness/timing.py` (new) | Times a stretch of work in milliseconds | `time` | Any agent can be timed, and tests give it a clock |
| `harness/model.py` (changed) | The model: the default, the timeout, the run's model and effort, a reply's tokens and cost, and which errors are worth waiting out | `langchain` | Everything about the model's provider in one place |
| `harness/checkpoints.py` (changed) | A shared pool of at most 4, a saver for each piece of work, and setting up the tables once for a run | `psycopg_pool`, `langgraph` | 25 claims on one saver would take turns |
| `harness/graphs.py`, `harness/steps.py` (changed) | `graphs.py` takes the retry settings from `agents.py`; `steps.py` loses `run_agent` | `langgraph` | Only the queue agent used the rest |
| `undercover/records.py` (new) | The typed answers the backend gives | `pydantic` | Keeps `backend.py` under 300 lines: shapes in one, calls in the other |
| `undercover/backend.py` (changed) | The new calls; ids encoded in every path | `records` | Still the only place with a path |
| `undercover/claim_graph.py` (changed) | Its two model nodes record each call | `harness`, `backend` | The only change to the graph |
| `undercover/claim_agent.py` (changed) | Works a claim for a run: times it, lets a busy model through, drops a held copy's progress | `harness`, `claim_graph` | The same job as today |
| `undercover/checkpoints.py` (changed) | The claim graph's checkpoints on `DATABASE_URL` | `harness` | |
| `service.py` (changed) | The entry point the backend calls: starts one run at a time, resumes signed-off claims, marks old runs stopped | `dispatcher`, `undercover`, `harness` | |
| `__main__.py` (changed) | Works one named claim | `undercover`, `harness` | |

Deleted: `undercover/queue_agent.py`, `harness/agents.py`, `harness/todos.py`, `harness/limits.py` and `backend/instructions/queue.md`.

Backend (`backend/`):

| Module | Its one job | Why |
|---|---|---|
| `store/claims.py`, `store/runs.py`, `store/answers.py`, `store/statements.py` (from `store.py`) | The queries for claims and records; for runs and their usage; for the answer key; and the shared way to run a statement | One file would pass 300 lines. The answer key's queries sit apart, so a test can say who may import them |
| `run_models.py` (new) | The shapes of runs, summaries and scores | `models.py` would pass 300 lines |
| `summary.py` (new) | Builds a dispatch's summary from its claims' records | A rule of its own, with no queries |
| `scoring.py` (new) | Scores answers against the handlers' | Pure functions on `Decimal`, checked by hand |
| `agent_service.py` (renamed) | Asks the agent's service to start a run or resume a claim, with typed answers | Still the only place with its address |
| `routes/runs.py` (changed) | The records the agent keeps of a run | By resource, as today |
| `routes/dispatches.py`, `routes/evaluations.py` (new) | Starting and reading dispatches; creating, starting and reading evaluations | `routes/evaluations.py` is the only importer of `store/answers.py` |
| `schema.py`, `db.py`, `seed.py`, `rules.py`, `models.py`, `routes/claims.py`, `routes/documents.py` (changed) | New tables; waiting for a connection; the answer key seeded; the rule for copies; the usage operations | |

API:

| Phase | Added | Removed |
|---|---|---|
| 1 | `record_model_call` `POST /api/claims/{claim_id}/model-calls`, `record_work_time` `POST /api/claims/{claim_id}/work-time` | |
| 2 | `create_dispatch` `POST /api/runs/dispatches`, `set_run_claims` `PUT /api/runs/{run_id}/claims`, `finish_run` `POST /api/runs/{run_id}/finish` (no body now), `stop_running_runs` `POST /api/runs/stop-running`, `get_current_dispatch` `GET /api/dispatches/current` | `start_run`, `get_current_run`, `set_todos`, `add_run_claim`, `get_queue_instructions` |
| 3 | `start_dispatch` `POST /api/dispatches` | |
| 4 | `create_evaluation` `POST /api/runs/evaluations`, `start_evaluation` `POST /api/evaluations`, `list_evaluations` `GET /api/evaluations`, `get_evaluation` `GET /api/evaluations/{run_id}`, `get_claim_evaluation` `GET /api/claims/{claim_id}/evaluation` | |

Dashboard (`dashboard/src/`): `http.ts` (new: requests and the backend's reason for a refusal), `api.ts` (claims) and `runs.ts` (new: dispatches and evaluations), `RunPanel.tsx`, `StartDispatch.tsx`, `AgentsField.tsx` (the 1 to 25 field both forms use), `ScoreboardPage.tsx`, `StartEvaluation.tsx`, `EvaluationPage.tsx`, `DecisionPanel.tsx` (moved out of `ClaimPage.tsx`), and changes to `App.tsx`, `route.ts`, `labels.ts`, `QueuePage.tsx`, `ClaimPage.tsx` and `InstructionsPage.tsx`. End-to-end: `run.spec.ts` and `scoreboard.spec.ts` (new), with changes to `queue.spec.ts`, `instructions.spec.ts`, `support.ts` and `stand-in-agent.ts`.

## Phase 1: the default model, cost and time

**What it builds.** GPT-6 Luna by default, and a record of every model call and every stretch of work.

- `harness/model.py`: `openai/gpt-6-luna` with reasoning effort `low`; with `MODEL_NAME` set, that model with no effort, which a run records as `none`; a 60 second timeout and no client retries; the tokens and `usage.cost` of a reply, as in the lab; the two errors worth waiting out, LangChain's `ModelRateLimitError` and `ModelTimeoutError`.
- Backend: tables `model_calls` and `work_times`, each with the claim and a `run_id` that may be empty, and the two operations. `run_id` is a required field that can be null, so no input is optional.
- Claim graph: `agent` and `decide` record the call straight after the reply, before `decide` checks it, so a failed attempt is counted.
- Claim agent: times each stretch of work and records it however the stretch ends.

**Why this way.** The brief puts this first, and everything later reads these records. Recording one row for each call and stretch, with its run, means a run's totals are a plain sum that includes failed attempts, with nothing to keep up to date.

**Success criteria**

- [x] `uv run pytest -q backend` passes, with tests that each operation stores its row, gives 404 for an unknown claim and 422 for a missing field, and keeps a cost of `"0.00043238"` exactly. (110 passed. Run on one folder, the coverage floor also counts the other folder's files and reports 50%, as it did before this build; `npm run check:python` judges coverage, at 98%.)
- [x] `uv run pytest -q agent` passes, with tests that:
  - [x] with no `MODEL_NAME` the model is `openai/gpt-6-luna` at `low`; with it, that model and `none`.
  - [x] a stub reply carrying `token_usage` records its tokens and cost, from both model nodes, including a decision that fails its check.
  - [x] a claim held for sign-off records two stretches of work, and an hour added to a fake clock between them is in neither.
  - [x] a failed attempt records its calls and its time.
- [x] `backend/tests/openapi.json` is saved with the command the failing test prints; the diff shows the two new operations only.
- [x] `npm run check:python` passes.

## Phase 2: the dispatcher in place of the queue agent

**What it builds.** The dispatcher, retries, shared connections and the run's records and panel. The queue agent and its to-do list go.

*The dispatcher* (`agent/dispatcher.py`).
- State: the run, its claim ids, and one line for each claim worked. `START` to `list_claims`, a conditional edge with one `Send` for each claim, `work_claim` to `END`, compiled with no checkpointer and invoked with `max_concurrency` N.
- `list_claims` takes the queue's claims in progress and waiting, oldest submitted first, leaves out any the service is resuming, and records them on the run.
- `work_claim` takes the claim's lock and calls `hand_off`. If the claim went back to the queue, it calls it once more.
- Its `RetryPolicy` retries the two busy errors. Its `error_handler` leaves the claim for the next dispatch and says why, so no error ends the dispatch.
- When the graph ends, the dispatcher finishes the run. If the dispatch itself breaks, it marks the run stopped.

*The claim agent.*
- `pick_up(claim_id, run)` answers with a line and whether the claim went back to the queue. It records usage under the run and tags the trace with the claim id and the run id. The session stays the thread id.
- A busy error passes through without failing the claim, so the next try carries on from the last saved step as the same attempt. Any other error is handled as today.

*Connections.* One pool of at most 4 checkpoint connections in each process, waiting rather than failing, and a `PostgresSaver` on it for each claim. The tables are set up once at the start of a run, not by 25 claims at once. The backend keeps 4 as a fixed pool with no overflow, so connections aren't closed and reopened under load, waits up to 60 seconds for one (30 on a locked SQLite file), and reads a claim with its decision, payment and sign-off in one query. The agent's backend client moves to `127.0.0.1` and a 90 second timeout.

*Records and screens.* `runs` becomes id, kind, status (`running`, `finished`, `stopped`), N, model, effort, start, finish and summary; `claims` gains `started_at`. The current dispatch returns each claim's status, decision, payout, start, time and cost, with the run's totals and summary. The queue page's run panel shows them, and the instructions page shows the claim agent's instructions only.

*What goes.* The queue agent, its middleware and instructions, `write_todos` and its end-to-end test. `uv run -m agent` needs a claim id.

**Why this way.** Code can choose the next claim, so there is no model to pay for or to wait on. Each claim keeps its own thread, so a sign-off days later or a crash touches one claim. The dispatcher saves nothing because the backend and each claim's thread already say what is left, which is what the next dispatch reads.

**Success criteria**

- [x] `uv.lock` has LangGraph 1.2.24 or later, and a test shows that a dispatch with one claim failing among several still returns.
- [x] `uv run pytest -q agent` passes, with tests on a stub model and an `InMemorySaver` that show:
  - [x] a dispatch works every claim in progress and waiting, oldest submitted first, and no other.
  - [x] never more than N claims are worked at once, for N of 1, 3 and 25, and N are when there are enough.
  - [x] a rate limit, and a timeout, that clear leave the same thread, no new attempt, one decision and one payment.
  - [x] a claim that stays busy is left in progress, the dispatch finishes the others, and the next dispatch carries it on.
  - [x] a claim that fails once goes back and is decided in the same dispatch; one that fails twice is left for a handler.
  - [x] a backend error on one claim doesn't stop the dispatch.
  - [x] a claim being resumed is left out; a sign-off during its claim's work waits its turn, and there is one payment.
  - [x] a claim worked by the dispatcher is not a child of the dispatcher's run, can be resumed from outside it, and is tagged with the run id.
  - [x] cost and time are recorded under the run, failed attempts included.
  - [x] the command line works a named claim and refuses to run without one.
- [x] `uv run pytest -q backend` passes, with tests for the run operations, the current dispatch's totals, and a summary built from records: the counts, each payout waiting for sign-off, and each claim left for a handler, in progress or waiting.
- [x] Without connecting, tests show the checkpoint pool and the backend pool each allow 4 at most and wait for a connection.
- [x] Both layout tests pass with the new rules: the harness imports nothing above it, `undercover` imports neither the dispatcher nor an entry point, the dispatcher doesn't import the claim agent, only the service imports the dispatcher, nothing in `agent/` imports `backend`, and queries are only in `backend/store/`, `db.py`, `schema.py` and `seed.py`.
- [x] `rg -ni "todo|queue_agent|queue\.md|claim_limit" agent backend dashboard/src e2e` finds nothing.
- [x] `vitest` passes at 80% or more, covering the run panel and the instructions page, and `e2e/run.spec.ts` shows a dispatch the test plays through the API, then its summary.
- [x] Through the Playwright MCP server on a local backend, the run panel shows a played dispatch's claims, cost, time and summary, in light and dark mode.
- [x] The saved API is updated, and `npm run check` passes.

## Phase 3: starting a dispatch from the dashboard

**What it builds.** The start button, the path from it to the agent's service, and one run at a time.

- Service: `POST /api/dispatches` takes `agents`. It takes the run lock and answers 202, or 409 while a run is going. In the background it sets up the checkpoints, runs the dispatcher and releases the lock.
- At start-up the service holds the run lock while it waits for the backend, which starts at the same time, then marks running runs stopped. A start in that moment is refused, so a new run can't be marked stopped by mistake.
- Backend: `start_dispatch` (N from 1 to 25) calls the service through `agent_service.py` and writes nothing. A refusal is passed on as 409, and an unreachable service gives 503, "The agent's service isn't running."
- Dashboard: on the queue page, "Claim agents at once" (1 to 25, starting at 3) and "Start dispatch", with the reason shown when a start is refused.
- The stand-in for the agent's service records each start it receives.

**Why this way.** The service owns the lock because it does the work, so there is no flag in the database to go stale. A restart releases the lock by itself, and marking old runs stopped makes the records agree.

**Success criteria**

- [x] `uv run pytest -q agent` passes, with tests that a start creates a dispatch with N and works the queue; a second start is refused while it runs and accepted after; start-up marks a running run stopped and refuses starts until then; a broken dispatch is marked stopped and frees the lock; 0 and 26 give 422; and the service's operations follow the API rules.
- [x] `uv run pytest -q backend` passes, with tests that the start passes N on and writes no row, and gives 409 and 503 with their reasons.
- [x] The claim agent's tools are unchanged, so it has none that starts a run.
- [x] `vitest` passes, covering the field's default and limits, the call, and both refusals.
- [x] `e2e/run.spec.ts` chooses 7, starts a dispatch on the dashboard and finds that the stand-in received 7.
- [x] Through the Playwright MCP server on a local backend with no agent service, "Start dispatch" says the service isn't running.
- [x] The saved API is updated, and `npm run check` passes.

## Phase 4: evaluations and the scoreboard

**What it builds.** The answer key in the backend, evaluations on copies, and the scoreboard.

- Seed: tables `held_out_claims` and `handler_decisions` (set, claim, decision, payout, `tiny`), filled from `data/evals/`. `data/security/` stays unloaded.
- Creating an evaluation copies the set's claims, whole or `tiny`, into `claims`, each with a new id in its row and its record, marked with the evaluation. `runs` gains the set and `tiny`, beside N, the model and the effort, and the run keeps which original each copy came from. The queue lists only claims with no evaluation, so a dispatch never sees a copy. A sign-off on a copy is refused (409).
- The service's `POST /api/evaluations` takes the set, `tiny` and `agents`, under the same lock. The dispatcher runs it with the evaluation's copies in place of the queue.
- A copy that pauses for sign-off counts as finished, and the claim agent deletes its saved progress. The run handed to it says whether a paused claim is kept.
- `scoring.py`, with the lab's measures: right means the same decision and a payout within $1; a wrongful decline costs $1,500, a wrongful approval its payout whether or not it was paid, a needless referral $50, and a wrong amount on a right approval the difference; an undecided claim counts as a referral.
- The agent's backend client encodes every id it puts in a path.
- Dashboard: a Scoreboard page (start form; evaluations newest first with set, claims, N, model, effort, status and every measure), a page for each evaluation (the handler's decision and payout beside the agent's, its reason, cost and time, misses marked in Raspberry, each claim linked), and a copy's claim page with no sign-off form and a link back.

**Why this way.** Copies in the same table mean the claim agent, the rules and the claim page work on them unchanged. Scoring in the backend from its own records keeps the answer key away from the agent: the agent asks only for claims, and the one operation that reads the key is one it never calls and can't be steered to.

**Success criteria**

- [x] `uv run pytest -q backend` passes, with tests that:
  - [x] a seed loads 25 held-out claims and 50 handler decisions, the queue stays at 25, and no claim operation returns a held-out claim.
  - [x] each set, whole and `tiny`, copies the right number of claims (25 or 5) with new ids, and the queue is unchanged.
  - [x] a sign-off on a copy is refused.
  - [x] every measure matches figures worked out by hand in the test from made-up handler decisions, including payouts $1.00 and $1.01 apart, each kind of mistake, an undecided claim and a stopped evaluation.
- [x] `uv run pytest -q agent` passes, with tests that:
  - [x] an evaluation leaves the queue as it was, and its held claims count as finished with no saved progress.
  - [x] a dispatch never lists a copy.
  - [x] `get_claim` on a copy holds nothing from the handlers' decisions.
  - [x] a claim tool given `../evaluations/x` as an id gets a refusal and nothing from the answer key.
  - [x] an evaluation is refused while a dispatch runs.
- [x] Layout tests show `store/answers.py` imported only by `routes/evaluations.py`, the answer key's tables named only in `schema.py`, `seed.py` and `store/answers.py`, and that nothing in `agent/` calls the operations that read evaluations.
- [x] `vitest` passes, covering the scoreboard, the evaluation page, both forms' values and a copy's claim page.
- [x] `e2e/scoreboard.spec.ts` starts an evaluation on the dashboard and finds that the stand-in received the set and N; plays one through the API and sees it on the scoreboard with its claims; opens a held copy with no sign-off form; and finds the queue's counts unchanged.
- [x] Through the Playwright MCP server on a local backend, the scoreboard and an evaluation page show a played evaluation, in light and dark mode, with misses easy to spot.
- [x] The saved API is updated, and `npm run check` passes.

## Phase 5: the live runs and the documents

**What it builds.** No new features: the brief's live runs on the default model, and the documents brought up to date.

The runs, in order, with nothing else using the database:

1. `npm run seed` once, then `npm run dev`.
2. Start a dispatch at N=3. When several claims are finished and some in progress, note their threads, attempts and times.
3. Kill every process listening on port 8002: `Get-NetTCPConnection -LocalPort 8002 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }` (on a Mac, `lsof -ti tcp:8002 | xargs kill -9`). Check that `npm run dev` stopped the others, then start it again.
4. Start a dispatch at N=25. During it, count connections and sign off one held claim.
5. Run an evaluation of the evaluation set at N=25, then one of the held-out set's `tiny` claims at N=5.
6. Read the N=25 dispatch from Langfuse's API.

Documents: `docs/SPEC.md` (the sections on working the queue and on what the team needs to see; the Rules stay as they are), `docs/TECH_STACK.md`, `docs/PROCESS.md` (these runs replace the five-claim cap), `docs/CODE_STANDARDS.md` (rules 9, 10 and 13) and `docs/STATUS.md`.

**Why this way.** Tests on stubs can't show real rate limits, the pooler's limit or the speed at 25, so these are checked once, by hand, in the order the brief gives.

**Success criteria**

- [x] With `.env` moved out of the way, then put back, `npm run check` is green. (Green: 266 Python, 51 vitest and 16 Playwright tests.)
- [x] After the kill, the N=3 dispatch shows as stopped, and the claims it left in progress are carried on by the N=25 dispatch with the same thread ids and attempts, each decided once. (CLM-1003, CLM-1004 and CLM-1012: same threads, attempt 0, one decision each.)
- [x] The new claims' start times show them started together, and the N=25 run's time is well under the sum of its claims' times. (16 new claims started within 1.5 seconds; 72 seconds against 17 minutes 40 seconds.)
- [x] I report each claim's time at N=25 beside N=3 for claims worked from the start. If they are slower, I say where the time goes: model time from Langfuse against the rest, and backend request times during and after the run. (Slower; see below.)
- [ ] Claims held for sign-off wait, and a sign-off on the dashboard shows "Paid" within five seconds, timed through the Playwright MCP server. **Not met under full load:** the page showed "Paid" after 7.0 and 5.3 seconds during the dispatch of 25, and 7.0 during the evaluation at 25. See below.
- [x] No claim fails for want of a database connection (no such error in the steps or the logs), and `select count(*) from pg_stat_activity where usename = 'postgres'`, through the Supabase MCP server, never shows more than 12. I report the highest. (None in the repeated runs, after the fix below. Highest count: 10.)
- [x] Both evaluations appear on the scoreboard with every measure, and the queue page's counts are the same before and after them. I report the measures. (The counts changed only by the one claim I signed off during the first evaluation.)
- [x] Langfuse's v2 observations API, filtered by the N=25 dispatch's tag, returns a session for each of its claims. (`dispatch-76f8cd4b`: 19 claims, 19 sessions, none missing.)
- [ ] The five documents describe the product as it now is, and every criterion in this plan is ticked. (The documents are updated. One criterion above is not met, so this stays open.)

### What the live runs showed

**A bug found, and a second reseed.** The first dispatch of 25 timed out 51 backend requests waiting for a database connection: five claims failed once and were retried, three were left in progress, none went to a handler and nothing was paid twice. FastAPI opened each request's connection on the same threads that run the routes, so with the model asking for many sections at once, waiting requests took all 40 threads and the four holding a connection could not finish. `db.py` now opens connections on threads of their own (a test with 120 requests at once fails without it). You chose to reseed again and repeat the whole sequence, which departs from the brief's one reseed. Everything below is from the repeat.

**Runs** (`openai/gpt-6-luna`, low effort):

| Run | Claims | Run time | Model cost |
|---|---|---|---|
| `dispatch-2ef9b00f`, N=3, killed | 6 finished, 3 left in progress | stopped | $0.013450 |
| `dispatch-76f8cd4b`, N=25 | 19: 18 decided, 1 waiting for sign-off | 72 s | $0.036525 |
| `evaluation-5642429d`, evaluation set, N=25 | 25 | 83 s | $0.047926 |
| `evaluation-c6341dd3`, held-out `tiny`, N=5 | 5 | 47 s | $0.010206 |

Supabase showed 9 to 10 `postgres` connections in every sample.

**Claim times, worked from the start** (seconds):

| | Claims | Each claim | Mean | Median | Model time, mean |
|---|---|---|---|---|---|
| N=3 | 6 | 1001 27.3, 1008 23.5, 1010 26.5, 1011 28.9, 1015 35.5, 1018 26.5 | 28.1 | 26.9 | 13.4 |
| N=25 | 16 | 1002 69.5, 1005 57.9, 1006 61.2, 1007 60.6, 1009 59.9, 1013 65.3, 1014 57.6, 1016 53.8, 1017 56.8, 1019 59.6, 1020 61.6, 1021 60.6, 1022 64.1, 1023 62.5, 1024 59.4, 1025 56.0 | 60.4 | 60.3 | 13.3 |

At N=25 each claim took about twice as long. Model time did not change (Langfuse generations), and claims made about as many model calls (7.7 against 7.5). The extra 32 seconds is waiting outside the model:

- Backend requests: a claim read took 653 ms on average during the dispatch (at most 1.4 s) against 123 ms after it. In Langfuse, reading a section took a median 1.03 s against 0.22 s at N=3, and reading a policy or a customer about 1.0 s against 0.12 s.
- Each claim sends about 38 steps to the backend, one at a time, and each model call and stretch of work is a request too. I judge these to be the largest part of the wait; I did not time the step requests or the checkpoint writes on their own.
- A backend request holds one of the four connections for several round trips of about 35 ms (the check as the connection is lent, the transaction's start, each query and its end).

**Sign-off.** The claim was paid 3.45 s and 3.3 s after the click during the dispatch of 25, and 5.3 s after it during the evaluation at 25 (from Langfuse's timing of the payment). The page showed "Paid" after 7.0 s, 5.3 s and 7.0 s. The brief's "pays within five seconds" held twice in three; showing it within five seconds did not. I made the page check every second after a sign-off (it was every two) before the third timing, which was not enough at full load. Likely remedies, none built: fewer round trips for each backend request, sending a node's steps together, and letting the resume reuse the claim it has already read.

**Evaluations.**

| Measure | Evaluation set, 25 | Held-out `tiny`, 5 |
|---|---|---|
| Decision accuracy | 80% | 100% |
| Accuracy | 80% | 100% |
| Cost of mistakes | $2,172.00 | $0.00 |
| Straight-through | 96% | 80% |
| Cost per claim | $0.001917 | $0.002041 |
| Time per claim | 71 s | 29 s |
| Run time | 83 s | 47 s |

All five misses on the evaluation set are claims the handlers referred and the agent decided: four it approved (costing their payouts, $672) and one it declined ($1,500).

**One difference from the brief's setup:** the test browser could not load `http://localhost:5173`, which answered other clients normally, so I watched the same dashboard through a second Vite server on `127.0.0.1`, against the same running backend and agent.

## Phase 6: review

Read the whole diff as a reviewer would, fix what I'd ask to change, then run `npm run check`. The checks from `docs/CODE_STANDARDS.md`, each with the search or test that shows it:

- [x] **1. Simple.** I list every new module and what it does, and cut anything with no use; `rg -n "create_agent|AgentMiddleware" agent` finds nothing. (Found nothing. Every new module is used; four small ones go beyond the layout (`DecisionBadge`, `StartForm`, `ClaimLink`, `Total`), each shared by two screens or forms. The review removed a reply that nothing read since the queue agent went.)
- [x] **2. Comments only when necessary.** `rg -n "^\s*#" backend agent --glob "!**/tests/**"` shows only comments that say why. (Each says why.)
- [x] **3. Concise, no emojis, no README.** `git status` shows no product README and no change to the root `README.md`; `rg -n "\p{Extended_Pictographic}" backend agent dashboard/src e2e docs` finds none. (No emoji, no README changed.)
- [x] **4. Not over-defensive.** I list each `try` and `except` added, each for a reason in the brief. (Added: a busy model (command line, claim agent), a broken dispatch marked stopped, work timed however it ends, the run lock freed, the backend not yet up, a service that can't be reached (503), a connection closed after its request and its thread limit made once per event loop.)
- [x] **5. uv.** `rg -n "python3" package.json lefthook.yml agent backend` finds nothing. (Found nothing.)
- [x] **6. TypeScript strict, no `any`.** `rg -n "\bany\b" dashboard/src e2e --glob "*.ts*"` finds no type; `tsc` passes. (The one match is the word in a comment.)
- [x] **7. Money.** `rg -n "float\(|: float|Float" backend agent` finds nothing that holds an amount or a cost; `rg -n "parseFloat|Number\(" dashboard/src` finds neither used on one. (The one `float` is the test stub standing in for OpenRouter's JSON number. `Number` reads an agent count, a share, and the whole dollars and cents of an amount into integer cents.)
- [x] **8. One job per module, under 300 lines.** Both layout tests pass; I report the longest files. (Longest Python files: `store/claims.py` 244, `undercover/backend.py` 223, `models.py` 204, `run_models.py` 202.)
- [x] **9. Say each thing once.** `rg -n "/api/" agent --glob "!**/tests/**"` finds paths only in `undercover/backend.py` and `service.py`; `rg -n "8002|UNDERCOVER_AGENT" backend --glob "!**/tests/**"` finds `agent_service.py` only; `rg -n "ModelRateLimitError" agent --glob "!**/tests/**"` finds `harness/model.py` only; the limit of 25 agents and the scoring amounts are each written once for each side that needs them. (As listed; the other `/api/` match is OpenRouter's address. 25 agents and the scoring amounts are written once on each side that needs them.)
- [x] **10. Layers point one way.** Both layout tests pass.
- [x] **11. Typed answers.** `rg -n "status_code|\.json\(\)" agent backend --glob "!**/tests/**"` finds them only in the two clients and the routes. (Only the two clients read a response; the other matches are status codes that routes declare.)
- [x] **12. Instructions are goals and limits.** `test_instructions.py` passes, and `git diff` shows `claim.md` unchanged. (`claim.md` is unchanged.)
- [x] **13. The answer key.** The layout tests from Phase 4 pass; `rg -ni "evals|handler_decisions|held_out" agent --glob "!**/tests/**"` finds only the request that starts an evaluation by its set's name. (The one match is the service's request to start an evaluation.)
- [x] `git log` shows a commit for each phase with the hook passing, no `--no-verify`, nothing pushed, and no file from outside the build. (One for each phase and one for each fix, nothing pushed.)
- [x] `npm run check` passes, and I report the results. (266 Python tests at 99% coverage, 51 vitest at 99%, 16 Playwright, with `.env` moved away.)
