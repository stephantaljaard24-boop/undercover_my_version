# Plan: the context layer, memory and the Gateway for the claim agent

This plan works from `docs/CONTEXT.md`. It takes the brief's five steps in order, one phase each, then the live checks after one reseed, then a review. Each phase ends with a commit, and its criteria are ticked off here as they pass.

SIDENOTE: For consistency with the course, please read `labs/week3day3.ipynb`, which deploys the app and the context layer, creates the Gateway and the memory, and runs the agent against them, without running it. Where the notebook and this document differ, follow this document.

I have read the notebook and run none of it. What I took from it:

- **Part 1** rebuilds the app's package as before (`server` group, `backend/`, `data/`, `dashboard/dist`) and prints the agent's API document, which should now list six operations.
- **Part 2** packages `context/` with the `context` group's Linux packages, deploys it as `context.server.handler` with no environment variables, and puts a Function URL with `AWS_IAM` auth in front of it. It posts `tools/list` to `/mcp` signed for the `lambda` service, and prints each tool's name and description.
- **Part 3** makes the context layer a second Gateway target, `undercover-context`, beside `undercover-app`, with a Cedar permit for each target and the forbid on `pay_claim` over $1,000. The agent then sees tools named `undercover-context___lookup_term`, `undercover-app___pay_claim` and so on.
- **Part 4** creates the memory with a Semantic strategy under `/customers/{actorId}/facts/` and a Summary strategy under `/customers/{actorId}/claims/{sessionId}/`.
- **Part 5** reseeds, works CLM-1005 and CLM-1006 with `uv run -m agent <claim>` and `UNDERCOVER_API` set to the app on Lambda, then searches the memory by customer.

Nothing in this plan creates anything on AWS, and no test calls AWS, a model, Supabase Auth or the Gateway.

## Open questions and assumptions

1. **The agent's six operations.** The brief names `get_claim_history`, but this build's operation is `get_customer` (a customer and their earlier claims), and the secure build's plan already decided not to rename it. I keep `get_customer`. The agent's API document then holds `get_claim`, `get_policy`, `get_customer`, `calculate_payout`, `record_decision` and `pay_claim`, and the model's own tool for the customer's history keeps the name `get_customer` but takes no input. If you would rather have `get_claim_history`, it is one rename of the operation, its tool, the notebook-facing name and the saved API, and I can do it in phase 2 on your word.
2. **Field names on a decision.** The brief says "the section and the reason", and the notebook's `record_decision` call passes `section=` and `reason=`. This build's fields are `policy_section` and `explanation`, used by the judge, the grading, the dashboard and the saved API. I keep them and name only the new fields as `context/data_dictionary.yaml` does (`calculation`, `decided_by`, `decided_at`, `manual_version`). The consequence: the notebook's cell that sends a referral paying $243.00 gets a 422 for the missing `policy_section` and `explanation`, where the brief's build would get the section 14 message. It is still a refusal by the app. Renaming the two fields is a wide change, so I won't do it unless you say so.
3. **The documents table and the contents.** This build has no documents table: it reads `data/policy_wording.md` and `data/claims_manual.md` for each request, and the agent finds sections with `get_contents` and `read_section`. The brief's instructions "still end with the contents of both documents", which in this build they don't yet. I add a `documents` table (name, version, text and the contents as numbered titles, all made at seeding from `context/`), and the configuration an agent is served ends with both contents, added when it is served and never stored in a version. That replaces the model's `get_contents` tool, and the brief's tool list for the context layer has no equivalent. "Contents" means the numbered titles that `get_contents` gives today.
4. **Plans in the database.** The app's payout rules read `data/plans.json` through a cache. The brief has seeding load `context/plans.yaml` "into the app's payout rules", and the app's package has no `context/`, so the rules must live in the database. I add a `payout_rules` table (one row, the plans, the add-ons and the benefits the deductible applies to, as JSON) written at seeding and read for each calculation. `payout.py` takes the rules as an argument. The meal allowance without receipts still comes from `data/company.json`, as the brief only moves the plans. It is the same $35 as `claim_rules.yaml` holds, so it is written in two places until data governance's file can feed it. I note this in `docs/STATUS.md`.
5. **YAML and money.** PyYAML reads `1500.00` as a float. The one loader in `context/files.py` reads every YAML float as a `Decimal`, and both the context server and seeding use it, so no float ever holds an amount.
6. **Seeding must not make the app import `context/`.** `backend/main.py` imports `backend.seed` at the top, and seeding now needs `context/` and PyYAML, which Lambda's package lacks. The startup hook in `main.py` imports `seed` itself when it runs, with a one-line comment saying why, and a test imports `backend.main` in a fresh process and checks that neither `context` nor `yaml` was loaded. `check:server` proves the same with only the `server` group installed. Then `pyyaml` goes in the project's dependencies and the `context` group only, not in `server`.
7. **The agent's address variable.** The notebook, the deployment and the later labs start the agent with `UNDERCOVER_API` set to the app on Lambda, but this build's agent reads `BACKEND_URL`, so Part 5 would quietly work against `127.0.0.1:8000`. In phase 1 the agent's client reads `UNDERCOVER_API` (default `http://127.0.0.1:8000`) in place of `BACKEND_URL`. The dashboard and the end-to-end setup keep `BACKEND_URL` for Vite's proxy.
8. **Money through the Gateway.** The agent's API document declares each decimal as a plain number, which the Gateway checks, and the Cedar rule reads `context.input.amount` as a decimal. So the Gateway route sends `amount`, `paid_by_others`, each line's `amount` and `hours` as JSON numbers, and the direct route keeps sending strings. The conversion is one function in `gateway_route.py`, the only place a float appears, and it has a comment saying so. It is safe because every amount is already rounded to the cent. I update the money rule in `docs/CODE_STANDARDS.md` to name this one exception.
9. **The MCP client.** I call tools with the `mcp` package's own streamable HTTP client (already in the lock at 1.30, through `langchain-mcp-adapters`), one session for each call, and not `MultiServerMCPClient`. A call then gives me `isError` and the text directly and raises `McpError` for a Gateway refusal, so neither route depends on the adapter's `handle_tool_errors` behavior. `mcp` becomes a direct dependency. If a Gateway call turns out to need the adapter, I'd switch in `mcp_calls.py` alone.
10. **Calling async code from the synchronous agent.** The bridge in `mcp_calls.py` makes a new event loop for each call, runs it with `run_until_complete`, and closes it, and never calls `set_event_loop`, so the thread's own loop is untouched (the trap your notes describe for Mangum). A test makes a call on the main thread and then asks the policy for that thread's loop.
11. **An attempt is a thread.** "The latest calculation for each claim's current attempt" is kept with the claim's `thread_id`, which changes on each start and stays the same when work carries on after a crash. A calculation from an earlier thread doesn't count.
12. **Recording a refused decision.** In this build the model doesn't call `record_decision`: the graph's `record` node does, from the model's structured decision. So "the agent can put it right and try again" becomes: when the app refuses a record with a 422 that names section 14, the node writes a refusal step and a message to the model giving the reason, and the graph goes back to the model to work and decide again (for example, to call `calculate_payout`). It does this at most twice more, and a third refusal fails the claim as any other error does.
13. **A refusal is told by its text.** A refused tool call reaches the stream as an error message, so the claim agent labels a refusal as the Gateway's when its text starts with `GatewayRefused`'s fixed opening, which is written once in `tool_route.py`. The payment's refusal never passes through the stream: the `pay` node records it directly.
14. **One shape for steps, made in phase 1.** The refusal, lookup and memory kinds, and the two fields that go with them, change the one `Step` model and the saved API. I add them all in phase 1 with the dashboard's types and labels, so the shape changes once. Each later phase starts producing its kind, and phase 5 builds the page.
15. **`search_documents`.** The app has no such operation in this build, so there is nothing to keep the behavior of. It returns the sections of either document that contain every word of the query, whatever its case, each with its document, number, title and file source, the same rule as `search_reference_data`.
16. **The memory search's exclusion.** The tool leaves out the summary of the claim it is working on. I assume each result's namespace or key names its claim, and I'll check on the first run with the real `AgentCoreMemoryStore` in a unit test of my own, since I can't call AWS. If the result doesn't say, I'll filter on the namespace the store reports for it.
17. **Port 8006.** The context layer takes it on the laptop, and the end-to-end judge stand-in has it too, which would refuse to start while `npm run dev` runs. The stand-in moves to 8005 (one constant in `e2e/stand-ins.ts`). **Built differently:** Windows reserves 8005 on this machine (`netsh int ipv4 show excludedportrange protocol=tcp`), so the stand-in is on 8009.
18. **Live runs.** After one `npm run seed`, on the default model, the direct route and memory off: CLM-1005, then CLM-1006, a dispatch at 25 and an evaluation of the evaluation set's five `tiny` claims. That is the whole list. I look at the pages through the Playwright MCP server, with a second Vite server on `127.0.0.1` if `localhost:5173` gives `ERR_EMPTY_RESPONSE`. If I can't read `HANDLER_PASSWORD` I'll ask you to sign in as Dana Whitfield in the browser it opens. I report what the runs spent.

## Layout

### New: `context/`, the context layer (data governance's seven files, plus our server)

- `files.py`: reads the seven files once, when it's imported, and names each one's source (a YAML file's `source:`, a document's front matter). It holds the one YAML loader that keeps decimals exact.
- `documents.py`: splits each document at its numbered headings into sections tagged with their document, number and title, leaves the front matter out, and searches sections.
- `answers.py`: the typed answers of the tools, each with its `file` and that file's source (system, owner, reviewed).
- `tools.py`: the seven tools as plain functions over what `files.py` loaded, so they are tested without a server.
- `server.py`: `build_server()` makes the FastMCP server (stateless, JSON responses, the tools registered with their one-line docstrings) and `handler` is the Lambda entry point.
- `__main__.py`: serves it on `127.0.0.1:8006` for the laptop, and wires nothing else.
- `tests/`: one test module for the files, one for each group of tools, one for the handler, and a layout test.
- Reason for the cuts: the tools are pure functions so most tests need no MCP; `server.py` only wires. `context/` imports nothing from `backend/` or `agent/`, and nothing imports it except `backend/context_rows.py` and the tests.

### New in `backend/`

- `context_rows.py`: the rows seeding takes from `context/`: the payout rules from `plans.yaml`, and each document's version, contents and text. It is the one backend module that imports `context`.
- `decision_models.py`: `Decision`, `RecordedDecision`, `Calculation` and their section 14 messages, moved out of `models.py` so it stays under 300 lines.
- `record_rules.py`: what a decision record needs under claims manual section 14, as functions that raise the 422.
- `payout_models.py`: the typed payout rules (plans, add-ons, deductible benefits).
- `store/calculations.py`: the latest calculation of a claim's thread. `store/decisions.py`: the decision's queries, moved out of `store/claims.py`. `store/documents.py` and `store/payout_rules.py`: what seeding loaded.

Changed: `backend/payout.py` (rules as an argument), `documents.py` (contents of a stored text), `routes/documents.py` (goes), `routes/claims.py` (the hold, the checks, the calculation kept), `routes/versions.py` (the contents added when a configuration is served), `routes/agent_api.py` (six operations), `schema.py`, `seed.py`, `main.py`, `models.py` (the step's new shape, the reads go).

### New in `agent/`

- `undercover/tool_route.py`: what a route is (`call(tool, arguments)` by the Gateway's names, `name_of` for the step), the refusal errors (`ToolRefused`, `GatewayRefused`), and (built in `route_choice.py` instead, to avoid a circular import) `choose_route()`, which reads `UNDERCOVER_GATEWAY_URL` and `UNDERCOVER_CONTEXT` when a claim graph is built and not at import. These variables are named nowhere else.
- `undercover/direct_route.py`: the app through the `Backend` client and the context layer over unsigned MCP. One module for this route.
- `undercover/gateway_route.py`: every tool and the payment through the Gateway, signed. One module for that route, with the one float.
- `undercover/mcp_calls.py`: one MCP tool call from synchronous code, on a loop of its own.
- `undercover/signing.py`: the `httpx.Auth` that signs a request with AWS Signature Version 4 for `bedrock-agentcore`, from the credentials and region the AWS CLI uses.
- `undercover/context_tools.py` (built in phase 2): the context layer's seven tools, whose answers leave what was looked up and its files as the artifact. `undercover/step_recording.py` makes a `lookup` step with its source of each file.
- `undercover/customer_memory.py`: choosing the store from `UNDERCOVER_MEMORY_ID`, saving a claim's two events, and the `search_memory` tool.
- `undercover/decision_recording.py`: the graph's `record`, `pay` and `sign_off` nodes, moved out of `claim_graph.py` so it stays under 300 lines, with the refusal handling.

Changed: `tools.py` (thin layers over a route), `claim_graph.py` (wiring), `claim_agent.py`, `backend.py`, `backend_connection.py`, `records.py`, `screening.py` (reads the claim the same way), `harness/steps.py` (a step's artifact and a tool's name), `harness/handoff.py` (`Run` says whether it is an evaluation).
The harness still knows nothing about claims, and the product still imports nothing above it.

### Changed in `dashboard/` and `e2e/`

`src/api.ts` (the new step and decision shapes), `ClaimPage.tsx` (steps and the new panel), a `StepList.tsx` and a `ContextUsed.tsx` pulled out of it, `DecisionPanel.tsx`, `labels.ts`. In `e2e/`, `support.ts` and `claim.spec.ts` (the reads go, one shared helper approves with a calculation), `stand-ins.ts` (the judge's port).

## Phase 1: Tools from the Gateway

**What it builds.** The claim agent's own tools as thin layers over a route, on two routes: through the Gateway, or straight to the app. This phase carries the app's tools only: `get_claim`, `get_policy`, `get_customer`, `get_contents`, `read_section` and `calculate_payout`. Phase 2 swaps the last two document tools for the context layer's.

- `tool_route.py`, `direct_route.py`, `gateway_route.py`, `mcp_calls.py` and `signing.py` as in the layout. A route calls a tool by its Gateway name (`undercover-app___get_claim`). The Gateway route sends it as it is; the direct route maps it to the `Backend` client. `choose_route()` returns the Gateway route when `UNDERCOVER_GATEWAY_URL` is set, with the AWS CLI's credentials and region, and the direct route otherwise.
- `tools.py` builds each claim's tools from the claim it is for, so `get_claim`, `get_policy`, `get_customer`, `read_section` and `calculate_payout` take no id from the model and fill in the claim's id, policy and customer. The graph is built for one claim at a time, so a closure holds them and the agent needs no `ToolRuntime`. `agent/undercover/records.py`'s `Claim` gains `policy_id` and `customer_id`.
- `get_claim` returns the same text on both routes: one function reformats the JSON the same way, and the security check reads the claim with it too.
- A refusal by the app comes back as `ToolRefused`, whichever route (the direct route's `Refused` is one), and the model sees it with its reason. The Gateway's refusal is `McpError` ("Tool Execution Denied"), which becomes `GatewayRefused`. The model sees that as a refusal and the claim goes on, and a refusal step labeled as the Gateway's is recorded.
- The payment goes through the route. When the Gateway refuses it, the `pay` node records a Gateway refusal step, asks the app to hold the claim for a sign-off, and goes to `sign_off`, so a handler can still pay it.
- The app gets `POST /api/claims/{claim_id}/hold` (`hold_for_sign_off`, the agent's key only, no body): an approved, unpaid claim in progress becomes `awaiting_sign_off`, a claim already waiting is returned as it is, and anything else gets 409. It stays off the agent's API document.
- The step's new shape (assumption 14): kinds `lookup`, `memory_search`, `memory_save` and `refusal` beside the four, and two required fields that may be null, `source` (`file`, `system`, `owner`, `reviewed`) and `refused_by` (`gateway`, or null). They are stored in two new columns, and the agent's `add_step` and the dashboard's `Step` type carry them.
- `harness/steps.py` passes a tool message's artifact on, calls a message with an error status a `refusal`, and takes a function that names each tool call. The claim agent's step recorder turns these into the typed step, and on the Gateway route names the model's tools as the Gateway does.
- Windows: the loop bridge, no signals, no POSIX paths. The agent stays synchronous.
- `backend_connection.py` reads `UNDERCOVER_API` (assumption 7).
- `docs/CODE_STANDARDS.md` rule 9 gets the one module for each route, and rule 7 the one float. `docs/TECH_STACK.md` and `docs/STATUS.md` say so.

**Why this way.** A route that takes a Gateway name and returns text means the same tools, names and inputs on both routes, and the difference is one module each. Building the tools per claim puts the claim's own ids in code, so the model can act only on its own claim (claims manual section 11). The hold is bookkeeping, so it stays off the Gateway, as the brief says.

**Success criteria**

- [x] `uv run pytest -q agent` passes, with tests that use stand-ins and never AWS, a model or the Gateway:
  - [x] Through a stand-in Gateway that names its tools `<target>___<operation>` and raises `McpError` ("Tool Execution Denied") for a payment over $1,000: the model's tools return the app's answers, `get_claim` returns the same text as on the direct route, and a payment within the limit is made.
  - [x] The same tools, names and inputs on the direct route, over the in-process app.
  - [x] No tool takes a claim, policy or customer id from the model (the tools' schemas show none), and a tool built for one claim reads only that claim's customer.
  - [x] The app refusing a call (for example a section that doesn't exist) gives the model a refusal with its reason on each route, and never a result that looks like success.
  - [x] The Gateway refusing a model tool gives the model a refusal, records a refusal step labeled `gateway`, and the claim's work goes on.
  - [x] The Gateway refusing the payment records a Gateway refusal, leaves the claim `awaiting_sign_off`, and a handler's sign-off then pays it, with the one payment.
  - [x] `choose_route()` reads the variables when it is called: a test sets `UNDERCOVER_GATEWAY_URL` after the modules are imported and gets the Gateway route.
  - [x] `signing.py` signs a request for `bedrock-agentcore` with fixed test credentials (an `Authorization` header with that service, `X-Amz-Date`, and the security token when there is one).
  - [x] A bridged MCP call on the main thread leaves that thread's event loop as it was, and a call made from a worker thread works.
- [x] `uv run pytest -q backend` passes, with tests for `hold_for_sign_off` (success, again, an unapproved claim, a paid claim, no key) and the step's new fields stored and returned. `test_access.py` lists the new operation as key-only.
- [x] The saved `backend/tests/openapi.json` is updated with the new operation and the step's shape, and `uv run pytest -q backend/tests/test_openapi.py` passes.
- [x] `npm run check:ts` passes, with the dashboard's `Step` type and labels covering every kind.
- [x] With `npm run dev` running and no `UNDERCOVER_GATEWAY_URL`, `uv run -m agent CLM-1001` decides the claim as before, and `GET /api/claims/CLM-1001/steps` shows its steps.
- [x] `npm run check:python` passes. `docs/STATUS.md` is updated. Commit.

## Phase 2: The context layer

**What it builds.** The context layer's MCP server, the app's side of it, and the agent's use of it.

The server (`context/`):

- Stateless streamable HTTP at `/mcp`, JSON responses, and every tool read-only with a one-line docstring and no optional inputs: `lookup_term(term)`, `describe_fields(record)`, `get_plan(plan)`, `get_claim_rules()`, `search_reference_data(query)`, `search_documents(query)` and `read_section(document, number)`.
- `lookup_term` matches a term in any case and gives its definition and the sections it comes from; an unknown term gets the glossary's list of terms. `describe_fields` takes `claim`, `policy` or `previous_claim`. `get_plan` takes `economy`, `premium` or `first` and gives the limits, waiting periods, deductible, the benefits the deductible applies to and the add-ons. A section that doesn't exist, or an unknown document, record or plan, is an error the caller sees as a refusal.
- Every answer carries its `file` and that file's source. The files are read once at import and the documents are split once, never for each request.
- Lambda: `handler` makes a fresh `build_server()` for each request and runs `Mangum(app, lifespan="auto")` on it, since the session manager can only run once. The server turns DNS rebinding protection off there and relies on the Function URL's IAM auth. It reads only files from its own package and needs no environment variables. On the laptop, `uv run -m context` runs one server on `127.0.0.1:8006`.
- `pyproject.toml` gets the `context` group (`mcp`, `mangum`, `pyyaml`); `pyyaml`, `mcp` go in the project's dependencies too. Ruff, pyright, pytest and coverage now include `context/`. `npm run check:context` imports `context.server` with only that group in a temporary environment, and `npm run check` runs it after `check:server`. `npm run dev` starts the context layer beside the others as `context`, and the pre-commit hook watches `context/**/*.py`. The e2e judge stand-in moves to port 8005.

The app:

- Seeding fills `payout_rules`, and `documents` with each document's version from its front matter (`2026.1` and `2026.2`). The product no longer reads `data/plans.json`, `data/policy_wording.md` or `data/claims_manual.md`, which stay in `data/`. The approval limit still comes from `data/company.json`.
- `search_documents`, `read_section` (the app's) and `get_contents`, with the `reads` table, `list_reads` and `SectionRead`, go. The claim agent's API document has the six operations, and `AGENT_OPERATIONS`, its docstring and `docs/SPEC.md`'s "eight operations" say so.
- The configuration an agent is served ends with the contents of both documents from the `documents` table. The stored version doesn't, and the Configuration page and the improver's diffs never see it.
- `backend/instructions/claim.md` says what the agent has to go on, as goals and with no tool names: UnderCover's context layer (what the data means, the plans, the claim rules, the outside facts claims turn on and the two documents, whose contents end the instructions). Its sentence about reading the contents first is reworded to match. Phase 4 adds the memory of the customer. The sentence in `improver.md` that lists the claim agent's tools is changed to name the new ones, and `test_instructions.py`'s list of tool names is updated.

The agent:

- `tools.py` swaps `get_contents` and `read_section` for the context layer's seven tools, named `undercover-context___<tool>` on a route. The model's `read_section` takes `document` and `number`. On the direct route they go to `UNDERCOVER_CONTEXT`, or `http://127.0.0.1:8006/mcp`, over unsigned MCP. The Gateway route signs every call for `bedrock-agentcore`.
- Each context tool puts its answer's `file` and source in the tool message's artifact, with what was looked up (a term, a plan, the rules, a record's fields, a search or a section). The step recorder makes a `lookup` step of it, in place of the old `tool_result`.

**Why this way.** Keeping the tools as plain functions makes the server cheap to test, and a fresh server for each Lambda request is what your team's experiment found to work with Mangum. Putting the contents in the served configuration keeps the improver's versions to the instructions the improver wrote.

**Success criteria**

- [x] `uv run pytest -q context` passes: each tool is called against the real files in `context/`, including an unknown term (the list of terms), a term in another case, a plan, a record, a search with no result, a search with several words, a section that doesn't exist and an unknown document. Every answer names its file and source, a document's front matter isn't in any section, and the files are read once (a test counts reads across many calls).
- [x] A test calls `context.server.handler` with Function URL events (payload 2.0, a Function URL's host), twice in one process: listing the tools and then calling one, and both succeed. It makes a loop of its own, as `backend/tests/test_lambda.py` does.
- [x] A test starts the server on a local port and lists and calls a tool over streamable HTTP with the agent's MCP call, so the real client and server meet.
- [x] `npm run check:context` passes, and a test fails if `context/` imports `backend` or `agent`, or a file runs over 300 lines.
- [x] `uv run pytest -q backend` passes, with tests that seeding loads the payout rules and the two documents with versions `2026.1` and `2026.2`, that a payout is worked out from the loaded rules and gives the same figures as before for the existing payout tests, that the served configuration ends with both contents while the stored version doesn't, and that `backend.main` imports in a fresh process without `context` or `yaml`. A layout test fails if a backend module other than `context_rows.py` names `context/`, or reads `plans.json` or the two data documents.
- [x] The tests for the agent's API document expect the six operations. The saved `openapi.json` is updated.
- [x] `uv run pytest -q agent` passes, with tests that the context tools work on the direct route against the real server, on the Gateway route against the stand-in (names `undercover-context___...`), that each makes a `lookup` step with its file and source, and that a refusal by the context layer reaches the model as a refusal on both routes.
- [x] With `npm run dev` running (the context layer included), `uv run -m agent CLM-1001` decides the claim, and the claim's steps include lookups from the context layer on the direct route. `curl.exe` to `http://127.0.0.1:8006/mcp` lists the tools.
- [x] `npm run check:python`, `npm run check:server`, `npm run check:context` and `npm run e2e` pass. `docs/TECH_STACK.md` (the deployment, the context layer's package and handler, the agent's settings), `docs/PROCESS.md`, `data/README.md` and `docs/STATUS.md` are updated. Commit.

## Phase 3: A complete decision record

**What it builds.** Claims manual section 14 as a check in the app and a fuller record on the claim.

- `calculate_payout` keeps its latest result for the claim's current thread (`calculations`), and its response is as before.
- `record_decision` takes `decided_by` with the decision, the payout, the section and the reason. The agent fills it in as the UnderCover Agent with the configuration's version, and the security check's referral as the security check, which sits outside the versions. The model never sees it. The graph is handed the version, and the claim agent's `Configuration` already has it.
- Refusals, each a 422 that names section 14 and says what is missing: a blank reason, section or maker, an approval that pays nothing, and a decline or referral that pays something (the request's own checks, which come before the app looks at the claim, so every claim gets the same answer), and then for an approval, no calculation on file for this attempt, or a payout that differs from it.
- The record holds the calculation (its lines and its payout, as `calculate_payout` gave them, or none for a decline or referral), `decided_by`, `decided_at` (the app's clock, UTC), and `manual_version` from the `documents` table. A handler's sign-off still adds who signed off and when. The same decision twice still counts as done.
- The agent's `record` node handles a section 14 refusal as assumption 12 says. `backend_connection.py` reads a validation error's list of messages into plain text, so the model and the log see "Claims manual section 14: ..." and not a list of dicts.
- The dashboard's `Decision` type carries the new fields and its lines in whole cents. The page shows them in phase 5.
- Many existing tests record approvals with payouts of their own. Each suite gets one shared helper and nothing else changes: backend tests write the calculation straight into the store, then send the maker; the agent tests' scripts call `calculate_payout` first; the end-to-end tests call the API with one `expense` line under `emergency_medical` for the payout plus the plan's deductible, found from a first calculation of the payout alone.
- `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the complete record.

**Built differently.** The decision shapes stay in `models.py`, which is under 300 lines, so there is no `decision_models.py`. The agent tests get the calculation from one autouse fixture in `agent/tests/conftest.py` that writes it before each approval is recorded (a test that asks for `no_calculation` doesn't get it), instead of scripting `calculate_payout` in every approval; the new tests in `test_record_refusals.py` script the real tool.

**Why this way.** A calculation tied to the thread means a record can't pass with a calculation from an earlier attempt, and a restarted claim keeps its own. Sending the failure back through the model's loop is the one way, in this graph, for the agent to put it right.

**Success criteria**

- [x] `uv run pytest -q backend` passes, with tests for each refusal (blank reason, section and maker, an approval paying nothing, a decline paying something, no calculation, a calculation of an earlier thread, a payout that differs) and that each message names section 14; the same answer on any claim for the request's checks; a complete approval with its calculation lines and payout on the record; a decline and a referral with no calculation; the maker, the time and the manual's version on the record; a sign-off adding to it; a repeated decision counting as done.
- [x] A referral by the security check records `decided_by` as the security check, with no calculation, and still passes.
- [x] `uv run pytest -q agent` passes, with tests that the graph fills in `decided_by` with the version, that an approval with no calculation is refused, goes back to the model and is recorded once the model calls `calculate_payout`, and that a third refusal fails the claim as any other error.
- [x] `openapi.json` is saved again, `npm run check:ts` and `npm run e2e` pass with the helpers in place.
- [x] After one `npm run seed`, `uv run -m agent CLM-1001` records a complete decision: `GET /api/claims/CLM-1001` shows the calculation, the maker, the time and the manual's version.
- [x] `npm run check:python` passes. Docs and `docs/STATUS.md` are updated. Commit.

## Phase 4: Memory of each customer

**What it builds.** The agent's own notes on each customer, in AgentCore Memory, off unless `UNDERCOVER_MEMORY_ID` is set.

- `langgraph-checkpoint-aws` joins the project's dependencies. When `UNDERCOVER_MEMORY_ID` is set (read when a graph is built), the graph is compiled with `AgentCoreMemoryStore(memory_id=..., region_name=...)`, in the AWS CLI's region. The checkpoints stay in Supabase.
- A `remember` node after `record`, so it runs once even when work carries on after a restart, saves two events with the customer as the actor and the claim as the session: the claim (its summary, the benefit claimed, the date and place of the incident and the items claimed) as the customer's message, and the decision with its payout, section and reason as the agent's. The story and the documents never go to memory. It runs in code every time. It writes a `memory_save` step saying what was saved. A store that can't be reached logs a warning and the claim keeps its decision.
- Nothing is saved for a claim the security check referred, or for an evaluation's copy: `Run` gets a flag that says it is an evaluation, which the dispatcher sets for evaluations, including a round's.
- `search_memory(query)` joins the model's tools only when memory is on and the run isn't an evaluation, decided when the graph is built. It searches only under `/customers/<this claim's customer>`, gives each memory's text, leaves out the summary of the claim being worked, writes a `memory_search` step with what it found, and gives an unreachable store's error to the model as a refusal.
- `backend/instructions/claim.md` also names the memory of the customer, as a goal. The claim history in the records still counts for repeat claims (claims manual section 9).
- `docs/SPEC.md`, `docs/TECH_STACK.md` (the agent's settings: `UNDERCOVER_GATEWAY_URL`, `UNDERCOVER_CONTEXT`, `UNDERCOVER_MEMORY_ID`, and the AWS credentials and region whenever the first or last is set) and `docs/STATUS.md` describe it.

**Built differently.** The store is not given to `compile`: `CustomerMemory` holds it, and the `remember` node and the `search_memory` tool both use that one object, which keeps a single way in. Without memory the graph keeps a no-op `remember` node, so the edges are the same. `Run`'s flag is called `evaluation`. The memory's search leaves out the claim's own summary by the namespace the record reports (`/customers/<customer>/claims/<claim>/`, the one the lab's Summary strategy makes), as assumption 16 expected; the Semantic strategy's facts are under `/facts/` and always come back. The saving, the search and the choice are in `customer_memory.py`, as planned.

**Why this way.** A node of its own after the record, rather than a tool the model might skip, makes the save certain and single. Tying the search to the claim's customer in code, not in a prompt, keeps one customer's memories out of another's claim (claims manual section 11).

**Success criteria**

- [x] `uv run pytest -q agent` passes, with a stand-in store (the same `put` and `search`, nothing else) and tests that:
  - [x] After a decision, exactly two events are saved, with the customer as actor and the claim as session, the first the claim's summary, benefit, date, place and items, the second the decision, payout, section and reason, and neither holds the story or a document's text.
  - [x] Nothing is saved for a claim the check referred, nor for an evaluation's copy, nor twice when the work is carried on.
  - [x] A search is made under the claim's own customer only, a second customer's memories never come back, and the claim's own summary is left out.
  - [x] With memory off, or in an evaluation, the model has no `search_memory`.
  - [x] A store that fails: saving logs a warning and the decision stands, searching gives the model a refusal.
  - [x] The memory steps are recorded.
- [x] `uv run pytest -q backend` and `npm run check:ts` pass.
- [x] With `npm run dev` running and no `UNDERCOVER_MEMORY_ID`, `uv run -m agent CLM-1001` works as before and `steps` show no memory tool. Checked after the pooler came back: after a reseed, CLM-1001 was approved at $420.00 and paid, with 20 tool calls and 15 lookups and no memory tool.
- [x] `npm run check:python` passes. `uv.lock` is updated. Docs and `docs/STATUS.md` are updated. Commit.

## Phase 5: Every step on the claim page

**What it builds.** The claim page shows each step as it happens, in the brand (`docs/BRAND.md`) and the dashboard's plain style.

- `StepList.tsx`: each step by its kind. A tool call, named as the Gateway names it on that route; a lookup, saying what was looked up and where it came from; a memory search with what it found, and a memory save with what was saved; and a refusal, which stands out in Raspberry, with the section 14 check's refusal and the agent's next attempt at the record following it, and anything the Gateway refused labeled as the Gateway's.
- `ContextUsed.tsx`: a Context used panel in place of Sections read, listing everything the agent looked up in the context layer once each, grouped by file, with each file's system, owner and review date. It is made from the steps, so there is no new operation.
- `DecisionPanel.tsx` shows the whole record from phase 3: the decision and payout, the calculation line by line, the section, the reason, who made it and when, the manual's version, and the sign-off. When a Gateway refusal held the payment, the blocked line says that the Gateway refused it, not that the payout is over the approval limit.
- The page keeps polling as it does now. Words follow the plain style, in US dollars.
- `docs/SPEC.md` and `docs/STATUS.md` describe the page.

**Success criteria**

- [x] `npm run check:ts` passes with 80% coverage, with tests for each kind of step (tool call by each route's name, lookup, memory search, memory save, a section 14 refusal followed by the next attempt, a Gateway refusal labeled), the Context used panel (grouped by file, each lookup once, with the source), and the decision panel with a calculation, a decline and a referral, and the held payment saying who refused it.
- [x] `npm run e2e` passes, with an end-to-end test that puts one claim in each state through the API, with made-up lookups and refusals, and sees them in the page.
- [x] Through the Playwright MCP server on `npm run dev` with a signed-in Dana Whitfield, CLM-1001's page shows its tool calls, lookups and the decision with its calculation, in light and dark mode at 1366 by 768. Screenshots checked for contrast and overflow. Checked with Dana Whitfield signed in by hand in the MCP browser (reading `HANDLER_PASSWORD` was refused): CLM-1005's and CLM-1006's pages in light and dark mode, with no overflow, and the decision record's payment line given a margin.
- [x] `npm run check` is green except what the live runs below add. Docs and `docs/STATUS.md` are updated. Commit.

## Phase 6: The live checks

After one `npm run seed`, on the default model, with `npm run dev` running (the context layer included), the direct route and memory off:

- [x] `uv run -m agent CLM-1005` decides and I report what it decided. Then `uv run -m agent CLM-1006`. CLM-1005 approved $243.00 and CLM-1006 approved $425.00, both paid.
- [x] A dispatch at N=25 works the rest of the queue as before, with no claim failing or paid twice. It was started at the agent's service, which the dashboard's button calls, because the browser sign-in wasn't available.
- [x] An evaluation of the evaluation set's five `tiny` claims, started at the agent's service like the dispatch. It finished with five copies decided.
- [x] Through the Playwright MCP server, Dana Whitfield sees, on CLM-1005's and CLM-1006's pages, the tool calls, the lookups with where each came from, the Context used panel and the decision with its calculation. The memory steps, the Gateway's names and its refusals are covered by the tests and not checked live.
- [x] I report what the runs spent, from the records, and note anything that failed. $0.0876 in all, and nothing failed.
- [x] `docs/STATUS.md` has the "Checked by hand" paragraph for this build, and every criterion here is ticked.

## Phase 7: Review

I read the whole diff as a reviewer would and fix what I'd ask to change. Then I run `npm run check` with `.env` moved out of the way and report the results. The criteria are the checks in `docs/CODE_STANDARDS.md`, each with the search or test that shows it:

- [x] Keep it simple, no emojis, no comments beyond what's needed, no `README`, the root `README.md` untouched: `git diff --stat` and a search for added comments and files.
- [x] No overly defensive code: each `except` added is read, and kept only where the brief asks for it (the memory's warning, the refusals).
- [x] Only `uv run` in scripts and docs: `grep -rn "python3" package.json docs`.
- [x] No `any` in TypeScript: `tsc` in strict mode, and `grep -rn ": any" dashboard/src e2e`.
- [x] No floats for money except the one Gateway conversion: a search for `float(` in `backend/`, `agent/` and `context/`, and the YAML loader's test of a `Decimal`.
- [x] One job per module and no file over 300 lines, no vague names: `test_layout.py` in `backend/`, `agent/` and `context/`.
- [x] Each thing once: the Gateway's variable names, the route modules, the `context/` path and the section split each in one place, shown by layout tests; and a search for each new path, constant and SQL statement.
- [x] Layers point one way, and nothing in `agent/` imports `backend`, `context/` imports neither, and `backend` imports `context` only in `context_rows.py`: the layout tests.
- [x] Callers get typed answers: no response object, URL or status code outside the clients and routes, and the new answers are models: `test_layout.py`, and a read of the routes.
- [x] The instructions are goals and limits, no numbered steps, no tool names and under 400 words each: `test_instructions.py`, with its updated list of tool names.
- [x] The answer key stays apart: `grep -rn "handler_decisions\|held_out" backend agent context` shows the same three readers as before.
- [x] `npm run check` is green with `.env` moved out of the way, on Windows too, and the pre-commit hook passed on every commit (no `--no-verify`).
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/PROCESS.md`, `docs/CODE_STANDARDS.md`, `docs/STATUS.md` and `data/README.md` describe the product as it now is.
- [x] Nothing in this change created anything on AWS, and nothing was pushed.

Reviewed on December 7, 2026: the added `except`s are the memory's warning and refusal, the section 14 and Gateway refusals, the Gateway's `McpError`, and `as_text`'s fallback for an answer that isn't JSON. The code standards were added to once, for `customer_memory.py`. `npm run check` was green with `.env` moved aside: 614 Python tests at 99.11% coverage, ruff and pyright clean, the server and context checks, 123 dashboard tests, and 32 end-to-end tests.
