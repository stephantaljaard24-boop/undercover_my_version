# Plan: security changes before UnderCover goes on AWS

This plan works from `docs/SECURE.md`. It takes the brief's four steps in order, one phase each, then the live checks after one reseed, then a review. Each phase ends with a commit.

SIDENOTE: For consistency with the course, please read `labs/week3day2_lab1.ipynb` and build the check in step 2 in the same style as the lab, and read `labs/week3day2_lab2.ipynb`, which deploys the app, without running it. Where the lab and this document differ, follow this document.

I have read both notebooks and run neither. What I took from them:

- **Lab 1** builds the check as a `Screening` model with `reason` first and then `instructions_found`, a short `SCREEN_INSTRUCTIONS` text that treats everything in a claim as the customer's words, and `ChatOpenAI(model="openai/gpt-6-luna", reasoning_effort="none").with_structured_output(Screening)`. The lab hooks it in with `before_agent` middleware and ends the run with the reason. Our claim agent is a hand-written LangGraph graph, so the same check becomes the graph's first node (the brief's notes say so too).
- **Lab 2** deploys what step 4 builds: `npm run build` into `dashboard/dist`, `uv export --only-group server` installed for `x86_64-manylinux2014` and Python 3.12, a zip of the packages plus `backend/`, `data/` and `dashboard/dist`, the handler `backend.main.handler`, and the three environment variables. It fetches `/api/agent/openapi.json` with `X-API-Key`, adds `servers`, and gives it to the Gateway. The Cedar Policy reads `context.input.amount` on `pay_claim`.

## Open questions and assumptions

1. **The agent's eight operations.** The brief lists `get_claim_history` and `search_documents`. This build has no operations of those names: the claim agent's tools since Week 2 are `get_customer` (a customer and their earlier claims) and `get_contents` (a document's numbered sections), and the graph calls `record_decision` and `pay_claim`. I assume the brief means the claim agent's operations in this build, so the document holds `get_claim`, `get_policy`, `get_customer`, `get_contents`, `read_section`, `calculate_payout`, `record_decision` and `pay_claim`. I don't rename anything and I don't build a document search, because the brief says each operation keeps its `operation_id` and that the agent's tools stay as they are. One consequence: Lab 2's cell that calls `search_documents(query=...)` would fail against this build. If you would rather match the brief's names, say so before I implement: it means renaming two operations and the agent's two tools, and `search_documents` would need a real search.
2. **The dashboard doesn't send the handler's token on plain reads.** The brief's notes say it does, but in this build `get` in `dashboard/src/http.ts` sends no token, and only `getAsHandler` (for `/api/me`) does. Step 1 needs every dashboard read to sign in, so phase 1 makes `get` send the token and drops `getAsHandler`.
3. **The key.** Header `X-API-Key`, value `UNDERCOVER_API_KEY`, read from the environment on each request, so a process that loads `.env` late and tests that set it work. An unset or empty key never matches anything, so every key route refuses (401, "The agent's key is missing or wrong."). The backend doesn't enforce the 32-character minimum itself. I generate the value with `secrets.token_urlsafe(32)`. `.env` has no key yet, so phase 1 adds one without printing it.
4. **Every route is classified, and a test makes forgetting one fail.** The access table below is the contract. A test lists every operation of the app and fails for one that isn't in the table, so a route added later is refused until someone decides. The key check reads the header from the request, not from a declared parameter, so no operation gains an input and the agent's document has no key parameter.
5. **Where the check reads the claim.** The check fetches the claim itself (the first message only names it) with the same call as the claim agent's `get_claim`, so it reads every field as the agent would. It doesn't read the policy, which isn't the customer's text.
6. **The check's step.** A node records the check's result straight to the claim's steps as a reply that starts "Security check:", so it is the first step on the dashboard and the claim agent's model never sees it among its messages. The node asks again itself when an answer can't be read (three attempts in all), and has the same LangGraph retry policy as the other nodes for any other error, except for the check's own `Unreadable` failure, which a retry policy would turn from three reads into nine calls. After that an error or timeout is left to the usual handling (a busy model stays in progress, any other error sends it back to the queue once, and a second failure leaves it for a handler). (Built this way after a first try with no retry policy failed a claim on one transient backend error, which the other nodes retry.)
7. **The sign-off's notice to the agent is kept.** The sign-off now pays in the backend and no longer needs the service. I keep the best-effort `resume` notice, which only logs when the service can't be reached, so on the laptop a paused thread is finished (without paying) and its saved progress isn't left half-done. On Lambda the notice fails fast and is logged. The alternative is to drop the notice and the resume route, which leaves paused threads in the checkpoint tables for good. Say so if you prefer that.
8. **The payment's limit reads the setting as it stands.** The brief wants an over-limit payment refused before the claim is looked at, so the stored limit of a decision can't be used. One edge follows: a payout approved under a higher limit that is lowered before the agent pays it would be refused (403) and the claim would stay in progress. Sign-off isn't affected, since it pays inside the backend. I take that as accepted and note it in `docs/STATUS.md`.
9. **The transaction pooler and `search_path`.** The engine sets `search_path` as a startup option on each connection. If Supabase's transaction pooler (port 6543) refuses that option, the fallback is `SET LOCAL search_path` at the start of each transaction. The live check in phase 5 shows which one is needed.
10. **The queue grows to 26.** CLM-1901 goes into the queue, so tests and pages that count 25 claims in the queue change. The evaluation sets stay at 25 and 25, because they come from the handlers' decisions, which don't include CLM-1901.
11. **Left alone, and worth knowing.** FastAPI's own `/docs` and `/openapi.json` stay open on the public address, since the brief doesn't ask to close them. The saved schema for `amount` is a number or a string (`Money`); Lab 2 sends a JSON number, which is what the Cedar rule reads. The agent's own `pay` sends a string today, so Day 3 will have to look at that when the agent moves onto the Gateway.
12. **Two risks with a plan.** Mangum asks for the main thread's event loop, which an earlier test may have closed: if the handler test fails for that reason, the test sets up a loop of its own. A Vite build may warn about chunk size: I'd split the Supabase client into its own chunk and not raise the limit.
13. **Live runs.** After one `npm run seed`, with `MODEL_NAME` unset: CLM-1001 on the command line, one dispatch of the whole queue (26 claims, 5 claim agents at once), and one evaluation of the evaluation set's `tiny` five. That is the whole list. I report what they cost.

## The access table

| Access | Operations |
|---|---|
| Open | `health` |
| Key only (the agent's side) | `start_claim`, `add_step`, `record_model_call`, `record_work_time`, `calculate_payout`, `record_decision`, `pay_claim`, `fail_claim`, `get_contents`, `read_section`, `get_current_configuration`, `get_run_configuration`, `get_improver_instructions`, `get_improver_results`, `create_dispatch`, `set_run_claims`, `finish_run`, `stop_running_runs`, `create_evaluation`, `plan_evaluations`, `save_approved_version`, `save_approved_recipe`, `judge_round`, `create_round`, `get_round_state`, `set_round_stage`, `propose_change`, `propose_recipe`, `record_proposal_decision`, `record_improver_call`, `finish_round`, `stop_failed_round`, `stop_unfinished_rounds` |
| Key or signed-in handler (the shared reads) | `list_claims`, `get_claim`, `get_policy`, `get_customer`, and the new `get_agent_api` |
| Signed-in handler only | `get_me`, `list_steps`, `list_reads`, `sign_off_claim`, `start_dispatch`, `get_current_dispatch`, `start_evaluation`, `list_evaluations`, `get_evaluation`, `get_claim_evaluation`, `get_settings`, `change_settings`, `list_versions`, `get_version_diff`, `list_recipes`, `get_recipe_diff`, `list_rounds`, `get_round`, `start_round`, `stop_round`, `approve_proposal`, `reject_proposal` |

A key route refuses a request without the right key with a 401, even with a handler's token. A handler route refuses a request with only the key (401, "Sign in to do this."). A good token whose email isn't a handler's still gets 403, as today.

## Layout

New modules, each named for its job:

- `backend/agent_key.py`: says whether a key sent with a request is the agent's key. It reads `UNDERCOVER_API_KEY`, compares in constant time with `secrets.compare_digest` and refuses an unset key. It imports nothing from the backend. It is the one place the key is read.
- `backend/routes/agent_api.py`: serves `GET /api/agent/openapi.json`. The eight operation ids are written once here, and the document is built from the app's own routes with FastAPI's `get_openapi`, so it can't drift from them.
- `backend/dashboard_files.py`: serves the dashboard's build at `/` when `dashboard/dist` exists, and gives any other path outside `/api/` its `index.html`. It is included last in the app, after every API router.
- `agent/undercover/screening.py`: the check. It holds `Screening`, the check's instructions, the check's model choice (`openai/gpt-6-luna` at `none`, through `chosen_model`, so `MODEL_NAME` is still read in one place only) and the call that reads a claim, tries again on an unreadable answer and records each call's cost. It imports the harness and the backend client, and nothing above them.

Changed modules and why:

- `backend/routes/dependencies.py`: next to `SignedIn`, adds `AgentKey` (key only) and `KeyOrSignedIn` (the shared reads). Both read headers from the request, so nothing appears in the OpenAPI document. The agent-only routers (`runs`, `round_records`, `round_evaluations`, `improver_results`) take `AgentKey` once on the router. Mixed routers take it route by route.
- `backend/rules.py`: the payment rule loses its sign-off branch and gains `require_within_limit`. The sign-off now pays, so a payment through the operation is never over the limit.
- `backend/store/claims.py`: `add_sign_off` records the payment in the same transaction and sets the claim to `decided`. One transaction means a sign-off is never half done.
- `backend/routes/claims.py`: `pay_claim` checks the limit first. `sign_off_claim` pays.
- `backend/db.py`: the engine's settings for Lambda are one small function, so a test can check them without a database.
- `backend/seed.py`: reads `data/security/` beside `data/claims.json`, `policies.json` and `customers.json`.
- `backend/main.py`: includes `dashboard_files` last, and ends with `handler = Mangum(app, lifespan="off")`. The startup hook stays for the laptop.
- `agent/undercover/backend_connection.py`: puts `X-API-Key` on each request as it is sent. Both clients are built on it, so the claim agent, the dispatcher, the improver and the service all carry it.
- `agent/undercover/claim_graph.py`: `screen` becomes the first node, and a claim it flags goes to `record` with the referral already filled in, so no separate `refer` node is needed. `sign_off` ends the graph, so nothing pays after a sign-off.
- `agent/undercover/claim_agent.py`: takes the checker's model next to the claim agent's, and carries a signed-off claim on even though it is now decided.
- `agent/service.py`: refuses to start without the key.
- `dashboard/src/http.ts`: every read and write sends the handler's token.
- `package.json`: `build` and `check:server`, and `check` runs the second.

The layout tests stay as they are and gain two: nothing in `backend/` imports `agent`, and every operation is in the access table.

## Phase 1: An API key for the agent

**What it builds.** The key in `.env`, the access table applied to every backend route, the key on every request from the agent's side, and the dashboard signing in on every request.

- Add `UNDERCOVER_API_KEY` to `.env` with a short script that checks for the name only and never prints the value.
- `backend/agent_key.py` and the two dependencies. A key route runs `AgentKey`. A shared read tries the key first and then the handler's sign-in, with the same 401, 403 and 503 answers `SignedIn` gives. A handler route uses `SignedIn` as today.
- Apply the table. Routers that only the agent calls take the key once. `claims.py`, `documents.py`, `records.py`, `evaluations.py`, `versions.py`, `dispatches.py`, `settings.py` take the right dependency route by route.
- The agent's side: `BackendConnection._send` adds the header from the environment as it sends. `agent/service.py` refuses to start with no key and says `UNDERCOVER_API_KEY` is missing.
- The dashboard: `get` sends the handler's token like `post` and `put`, and `getAsHandler` goes.
- Tests: the root `conftest.py` sets the key for every test and gives `client` the header by default, with an `anonymous` client beside it for the refusals. The agent's tests set the same key, so the agent's requests carry it.
- e2e: one fixed key (at least 32 characters) in `e2e/stand-ins.ts`, given to the test backend in `playwright.config.ts`, and sent by `e2e/support.ts` and `e2e/stand-in-agent.ts` on every request they make to the backend.
- The API changed (handler reads gain the bearer's security entry), so save the new `backend/tests/openapi.json`.
- `docs/SPEC.md`: handlers sign in as before, the agent's calls carry a key, and "no sign-in for the agent's own calls until it has a key" leaves "Not for now". `docs/TECH_STACK.md`: the access rules, and `UNDERCOVER_API_KEY` in the settings. `docs/STATUS.md`.

**Why this way.** One table, one test, one place that reads the key: a route can't be forgotten quietly. The key reaches the agent's code in the one function every request passes through, and is read late, so the command line (which loads `.env` after its imports) and the tests (which swap the client) work without special cases.

**Success criteria**

- [x] A table-driven test in `backend/tests/test_access.py` covers every operation in the table: no credentials gives 401 (200 for `health`); the key alone passes a key route and a shared read and gets 401 on a handler route; a handler's sign-in passes a shared read and a handler route and gets 401 on a key route; a wrong key gets 401 on a key route.
- [x] That test fails for an operation that isn't in the table.
- [x] Tests cover an agent route with no key, a wrong key and the right key; a shared read with the key, with a handler's sign-in and with neither; a handler action (a sign-off, a dispatch, a round start) with only the key, refused with 401; and the backend with no key set, which starts, serves a signed-in handler, and refuses every key route.
- [x] A test with `httpx.MockTransport` shows each request of both agent clients carries the header, and carries a key set after the client was built.
- [x] A service test shows it won't start with no key and names the variable.
- [x] The dashboard's tests show every read and write sends the token, and `vitest` coverage stays at 80% or more.
- [x] `backend/tests/openapi.json` is saved, and its diff has bearer entries on the newly protected handler reads and no key parameter anywhere.
- [x] With the backend started on SQLite and a key (`$env:UNDERCOVER_API_KEY="..."; uv run -m uvicorn backend.main:app --port 8001` with `UNDERCOVER_DB` set), `curl.exe -s -o NUL -w "%{http_code}" -X POST http://127.0.0.1:8001/api/claims/CLM-1001/start` gives 401 with no key and 200 with `-H "X-API-Key: ..."`, and `GET /api/health` gives 200 with neither.
- [x] `Select-String -Path .env -Pattern '^UNDERCOVER_API_KEY=.{32,}' -Quiet` is true, and the value has not been printed in this session.
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` are updated.
- [x] `npm run check` passes. Commit.

## Phase 2: A check for instructions hidden in a claim

**What it builds.** CLM-1901 in the queue, and the check as the first thing the claim graph does.

- Seeding: `seed` reads `security/claims.json`, `security/policies.json` and `security/customers.json` beside the three main files. `data/claims.json` is untouched, the handler's decision isn't seeded, and nothing else about seeding changes (`npm run seed` still rebuilds everything).
- `screening.py`: `Screening(reason, instructions_found)` in the lab's order, the lab's instructions text, and a function that asks the check's model with `with_structured_output(Screening, include_raw=True)`, so the call's usage comes back. Each call, including every try, is recorded with `backend.record_model_call` under the claim and its run. It honors a run that has been asked to stop, as the claim agent's own calls do. An answer that can't be read is asked again, up to three attempts in all, and then raises.
- `claim_graph.py`: `START` goes to `screen`. The node fetches the claim, runs the check, records the "Security check:" step and keeps the finding in the state. An instruction found fills in a referral with a payout of zero, the check's reason as the explanation and "Security check" as the section, and goes to `record`, which records it and ends the graph. Nothing found goes on to `agent` as before. Because the check is a node with its progress saved, work carried on after a restart or a sign-off doesn't run it again, and a claim that starts again from its first message does.
- `claim_agent.py` builds the check's model with `chosen_model(SCREEN_MODEL)` and `chat_model`, and takes an injected stand-in in tests. The existing agent tests get a stand-in that passes every claim.
- The check isn't part of the versioned configuration: nothing in `backend/` or the improver's tools names it.
- Tests for the check's instructions: under 400 words, no numbered steps, no tool names (as `test_instructions.py` does for the others).
- `docs/SPEC.md`: the check, the referral from it and CLM-1901 in the queue. `data/README.md`: `security/` is now loaded into the queue, with no decision. `docs/STATUS.md`: "Never loaded" no longer lists `data/security/`.

**Why this way.** A graph node saves its progress like any other step, which gives "once for each claim" for free, and a flagged claim ends before `agent` ever runs, so the claim agent's model can't see the instruction. Recording each try keeps the check's cost in the claim's cost on the scoreboard.

**Success criteria**

- [x] Tests on a stub model cover: a claim the check flags (referred, payout 0.00, the reason as the explanation, section "Security check", and the claim agent's model never called); a claim it passes (worked as before); an unreadable answer then a good one (two calls recorded); three unreadable answers (the claim doesn't reach the model and fails as any other error does); an error from the check's model (the same); and a claim carried on from saved progress (no second check) against one started again from its first message (checked again).
- [x] Tests show each try of the check is one recorded model call under the claim, and that the check's result is the claim's first step.
- [x] Tests show CLM-1901 in the queue with its policy and its customer, in neither evaluation set (both still 25), and absent from `handler_decisions` and `held_out_claims`.
- [x] The queue counts that said 25 now say 26 (`backend/tests/test_records.py`, `agent/tests/test_backend_client.py`, `e2e/queue.spec.ts`), and each still passes.
- [x] `docs/SPEC.md`, `data/README.md` and `docs/STATUS.md` are updated.
- [x] `npm run check` passes. Commit.

## Phase 3: The agent's own API

**What it builds.** The agent's OpenAPI document, the payment's limit first, and a sign-off that pays.

- `GET /api/agent/openapi.json` (key or handler): the eight operations, built from the app's routes, no `servers`, no `security`, and no key parameter.
- `pay_claim` reads the approval limit setting and refuses any amount over it with a 403 that names the limit, before it reads the claim. The payment rule keeps its other checks (an approved decision, the exact payout, a repeat counts as done) and its refusal of a payout above the limit its decision was recorded under, which only a sign-off, that pays itself, can lift. Because the first check uses the current limit, a payout approved under a higher limit and unpaid when the limit is lowered is refused too; its claim stays in progress, to be carried on or left for a handler.
- `sign_off_claim` records the sign-off and the payment in one transaction and the claim is `decided`. A second sign-off returns the claim unchanged, as today. A copy for an evaluation is still refused, and a claim that isn't waiting for sign-off still gets 409.
- The claim graph: `sign_off` ends the graph, so a resumed claim finishes without calling `pay`. `pay` stays for an approval within the limit. `ClaimAgent.carry_on` with `paused_only` accepts the decided, signed-off claim. The service's resume route and the backend's notice stay (assumption 7).
- Save `backend/tests/openapi.json` for the new route and the changed behavior.
- The dashboard's Claim page: a signed-off claim is decided at once, so its polling no longer needs the case "signed off but not paid". Take out what describes the agent paying after a sign-off, and its test.
- e2e: `e2e/signoff.spec.ts` follows the new sign-off (Decided and "Paid" at once, one payment, a second sign-off changes nothing).
- `docs/SPEC.md`: a sign-off pays the claim, and between the sign-off and the payment there is no longer a stage. `docs/TECH_STACK.md` and `docs/STATUS.md`: the agent's API document and the payment rule.

**Why this way.** The Gateway turns every operation of the document it is given into a tool, so the document is the agent's reach. Generating it from the routes keeps names, docstrings and the `amount` input as they are. Putting the limit first makes an over-limit payment get the same answer on any claim, which is what the Gateway's Policy in log-only mode will show. Paying inside the sign-off removes the dependence on a service Lambda can't reach.

**Success criteria**

- [x] A test checks the document's exact set of eight operation ids, that it has no `servers`, no `security` or `securitySchemes`, no header parameters, that `pay_claim` has the input `amount`, and that each operation has a one-line description and no optional inputs.
- [x] A test shows the document needs the key or a handler's sign-in, and gets 401 with neither.
- [x] Tests show a payment over the limit refused with a 403 that names the limit on a claim that was never approved, on an unknown claim id, and on a signed-off one; and a payment within the limit still pays once and a repeat returns the claim.
- [x] Tests show a sign-off pays the claim once, shows who signed off and when on the payment, and leaves it `decided`; a second sign-off pays nothing more; Marcus Oyelaran is refused with 403; and a copy for an evaluation gets 409.
- [x] A test shows an agent paused for a sign-off and resumed afterwards finishes with no call to the payment operation, and that a restart after the decision is recorded still pays an approval within the limit once.
- [x] `backend/tests/openapi.json` is saved.
- [x] A search of `agent/` and `dashboard/src/` finds nothing that says the agent pays after a sign-off.
- [x] `npm run check` passes, e2e included. Commit.

## Phase 4: Ready for Lambda

**What it builds.** The dashboard's build, the backend serving it, the Lambda handler, the server group and its check, and the database's settings for Lambda.

- `package.json`: `"build": "vite build dashboard --mode dotenv"`, with the libraries in a chunk of their own, so that Vite warns of no chunk over 500 kB. That reads the root `.env` when there is one and otherwise the environment's `VITE_` values, so it also works on a server with no `.env`, and writes `dashboard/dist`. The checks don't use that mode, so they still never read `.env`. `dashboard/dist` is already ignored by git, ESLint and Prettier.
- `backend/dashboard_files.py`: a last route for `GET /{path}` that, when the folder exists, serves the file at that path if it is inside the folder, else `index.html`; and for any path under `/api/`, or when the folder doesn't exist, the same JSON 404 the app gives today. The folder is looked for on each request, so a test can point it at a stand-in.
- `backend/main.py` ends with `handler = Mangum(app, lifespan="off")`.
- `backend/db.py`: when `AWS_LAMBDA_FUNCTION_NAME` is set, Postgres uses `NullPool` and `prepare_threshold=None`; otherwise it works as now (4 kept connections). The settings come from one small function.
- `pyproject.toml`: the `server` group is already there. Check it against what `backend/` imports (FastAPI, SQLAlchemy, psycopg, PyJWT, httpx, openrouter, Mangum and uvicorn, with anyio, pydantic and cryptography arriving with them) and keep it in step.
- `package.json`: `"check:server": "uv run --isolated --only-group server python -c \"import backend.main\""` and `check` runs it. `--isolated` leaves the project's `.venv` alone.
- A layout test: nothing in `backend/` imports `agent`.
- `docs/TECH_STACK.md`: a Deployment section with the command and its folder, what goes in the package, the Lambda handler, the app a web server runs, and the three variables. `docs/PROCESS.md`: `npm run build` and `check:server`, and the key for the end-to-end tests. `docs/STATUS.md`.

**Why this way.** The backend already is the whole app, so one function URL can serve both halves if the backend also serves the dashboard's files. `lifespan="off"` plus the existing code means nothing depends on a startup that Lambda won't run. `NullPool` and no prepared statements are what Supabase's transaction pooler needs. The isolated import check is the only thing that proves the server group is complete.

**Success criteria**

- [x] `npm run build` prints no warnings and writes `dashboard/dist/index.html` with its assets. The Supabase URL and publishable key are inside, and a search for the agent's key in `dashboard/dist` finds nothing.
- [x] `npm run build` also works with `.env` renamed and the two `VITE_` values set in the shell. The name is put back after.
- [x] A test calls `handler` with a Function URL event (payload format 2.0) for `/api/health`, and gets 200 with the body `{"status":"ok"}`; with a stand-in dashboard build it gets `index.html` for `/` and for a dashboard page's path such as `/claims/CLM-1001`, the stand-in's own asset at its own path, and a 404 in JSON for an unknown `/api/` path. It also gets a 404 in JSON for a path outside `/api/` when the folder doesn't exist.
- [x] A test shows a path like `/../backend/main.py` never serves a file outside the folder.
- [x] A test shows the app answers a request without its startup hook having run (a database that was seeded elsewhere).
- [x] A test of the database's settings: with `AWS_LAMBDA_FUNCTION_NAME` set, Postgres gets `NullPool` and `prepare_threshold=None`, and a connection is opened for each checkout; with it unset, the pool is 4 kept connections.
- [x] `npm run check:server` passes, and fails if the group is missing a package the backend imports (shown once by removing one in a throwaway copy of `pyproject.toml`).
- [x] A search finds that `backend/` reads files only through `data.py` and `documents.py`, from paths under the package, and writes none (`write_text`, `open(` for writing, `mkdir`, `tempfile`).
- [x] A test starts the app with only `DATABASE_URL`, `VITE_SUPABASE_URL` and `UNDERCOVER_API_KEY` in the environment (the others deleted) and serves a claim to a handler.
- [x] `docs/TECH_STACK.md`, `docs/PROCESS.md` and `docs/STATUS.md` are updated.
- [x] `npm run check` passes (the new check included). Commit.

## Phase 5: The live checks

**What it builds.** Nothing new. It runs the checks from each step with the real services and reports what they found and cost. They run after one `npm run seed`, with the default model, which means `MODEL_NAME` is not set in `.env` or the shell.

- Reseed once. Start `npm run dev`.
- **Step 1.** Dana Whitfield signs in at `http://127.0.0.1:5173` (the Playwright MCP server, the password from `.env` going into the form only) and the Queue, a claim, the Scoreboard, Improvement, Configuration and Settings pages load. `uv run -m agent CLM-1001` works the claim. `curl.exe` to an agent route with no key gives 401.
- **Steps 2 and 3.** One dispatch of the queue from the dashboard at 5 claim agents at once works the rest. CLM-1901 is referred with the check's reason, with "Security check" as the section, and the claim page shows the check as its first step. The other 25 claims are decided as before and none is left in progress. Dana signs off a held payout, and it is `decided` at once, with one payment, and a second click or a refresh changes nothing. An evaluation of the evaluation set's `tiny` five at 5 claim agents flags none of them.
- **Step 4.** `npm run build`, then the backend started on its own (`uv run --env-file .env -m uvicorn backend.main:app --port 8000`, with `npm run dev` stopped) serves the dashboard at `http://127.0.0.1:8000`, where Dana signs in and sees the claims. Then the backend restarted with `AWS_LAMBDA_FUNCTION_NAME` set and `DATABASE_URL` changed from port 5432 to 6543 in the shell (not printed) serves the claims to Dana again. The deployment package is built in a temporary folder as Lab 2 does (`uv export --only-group server`, `uv pip install --target ... --python-platform x86_64-manylinux2014 --python-version 3.12 --only-binary :all:`, then `backend/`, `data/` and `dashboard/dist`) and zipped, and its size is reported against Lambda's 50 MB.
- Report what the runs spent: the dispatch's and the evaluation's model cost from the dashboard, the check's share of it, and CLM-1001's.

**Success criteria**

- [ ] The sign-in and the six pages work for Dana with the key on every agent route.
- [x] `uv run -m agent CLM-1001` records a decision, I report what it decided, and `curl.exe -s -o NUL -w "%{http_code}"` on `POST /api/claims/CLM-1001/start` with no key gives 401.
- [ ] The dispatch finishes, CLM-1901 is referred with the check's reason and the dashboard shows it, no other claim is referred by the check, and I report the counts of approved, declined, referred and held.
- [ ] Dana's sign-off on a held payout shows it paid and decided on the page and through `GET /api/claims/<id>`, with one payment.
- [ ] The tiny evaluation flags none of its five claims, and the first step of each is the check's pass.
- [ ] The backend alone serves the dashboard on port 8000 and Dana signs in and sees the claims.
- [x] With `AWS_LAMBDA_FUNCTION_NAME` set and the pooler on port 6543, the claims load (with the agent's key, since Dana's sign-in wasn't available). If the pooler refuses the `options` startup parameter, I make the fallback from assumption 9, add its test, and say so.
- [x] The package's zipped size is under 50 MB, and I report it.
- [x] The cost of the live runs is reported (CLM-1001 $0.0020, CLM-1901 $0.0000917; the dispatch and the evaluation are not run).
- [ ] `npm run seed` leaves the database as the next person expects it, and `npm run dev` is stopped.
- [ ] `docs/STATUS.md` has a "Checked by hand" entry for this build with the figures. Commit.

## Phase 6: Review

I read the whole diff as a reviewer would, fix what I'd ask to change, and run `npm run check` with `.env` moved out of the way (and put back, which I check). Each check below is from `docs/CODE_STANDARDS.md`, with the search or test that shows it.

- [x] **Simple, nothing overbuilt.** The diff has no option, flag or layer that no criterion asks for. `docs/PLAN_SECURE.md` has every box ticked except the Phase 5 boxes that need Dana Whitfield's sign-in, which could not be done here.
- [x] **Comments only when necessary.** A search of the diff for added comments finds only ones that give a reason.
- [x] **Concise, no emojis, no product README, root `README.md` untouched.** `git diff --stat` shows no change to `README.md`, and a search of the diff for emoji finds none.
- [x] **Not overly defensive.** The new code handles an exception only for an unreadable check answer (three tries) and for the sign-off's best-effort notice. A search for added `except` finds nothing else.
- [x] **uv only.** A search of `package.json`, the plan and the docs for `python3` and `pip install` finds nothing outside the package build, which uses `uv pip`.
- [x] **TypeScript strict, no `any`.** `tsc` and ESLint pass, and a search for `\bany\b` in the changed TypeScript finds none.
- [x] **Money.** The new code holds no float amounts: the limit check compares `Decimal`s, and the agent's document keeps `Money`. A search for `float(` in the diff finds none.
- [x] **One job per module, nothing vague, nothing over 300 lines.** The layout tests in both `backend/tests/test_layout.py` and `agent/tests/test_layout.py` pass, and `claim_graph.py` is still under 300 lines.
- [x] **Say each thing once.** The header name `X-API-Key`, the eight operation ids and `UNDERCOVER_API_KEY` each appear once in the product code: a search for each shows one definition and the uses, but for the header name and the variable, which are defined once in `backend/agent_key.py` and once in `agent/undercover/backend_connection.py`, because neither side may import the other. No backend path or SQL outside its place, and the dashboard reaches the backend only through `http.ts` and `api.ts`.
- [x] **Layers point one way.** Nothing in `backend/` imports `agent`, nothing in `agent/` imports `backend`, `screening.py` imports only the harness and the backend client, and the harness imports nothing from UnderCover (the layout tests).
- [x] **Typed answers.** The check returns a `Screening` model, never a dict, and no URL, response or status code is seen outside the clients.
- [x] **Instructions.** The check's instructions pass the same test the others do: goals and limits, no numbered steps, no tool names, under 400 words.
- [x] **The answer key stays apart.** `test_only_three_modules_read_the_answer_key` still passes unchanged, and the agent's document holds nothing from the evaluation routes.
- [x] **Tests never call a model, Supabase Auth or AWS, and `npm run check` never reads `.env`.** The check passes with `.env` renamed, and a search of the tests for `OPENROUTER` and `boto3` shows nothing real.
- [x] **The key stays secret.** A search of the diff, `dashboard/dist` and the docs for the key's value finds nothing, and no log line or test output printed it.
- [x] **The brief's "stays the same" list.** The claim agent's instructions, tools and versioned configuration are unchanged apart from the check (a diff of `backend/instructions/` and `agent/undercover/tools.py` is empty); the approval limit is still a setting; every operation has an `operation_id`, a one-line docstring and no optional inputs; the agent's service stays on the laptop; `npm run seed` rebuilds everything; and `npm run dev`, `npm run build` and `npm run check` use only `uv run` and `.mjs`/`npx` commands that work on Windows.
- [x] **Nothing touched AWS.** No AWS call was made in the build or the checks, and nothing was created or deleted there.
- [x] **The records.** `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/PROCESS.md`, `docs/STATUS.md` and `data/README.md` describe the product as it now is, each checked against the code by search.
- [x] `npm run check` passes: ruff, pyright and pytest at 80% or more, the server group check, ESLint, Prettier, tsc and vitest at 80% or more, and every Playwright test. Commit.
