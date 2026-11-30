# Plan: an improver for the claim agent, and handlers who sign in

This build puts the improvement loop in the product. Handlers sign in. The claim agent's configuration is kept in versions. A judge grades each explanation in an evaluation. An improver proposes changes, a handler approves them, and the backend keeps or rolls back each version on the held-out claims. It works from `docs/IMPROVE.md`, in six build phases and a review.

SIDENOTE (from the brief): For consistency with the course, please read `labs/week2day5.ipynb` and build the judge, the configuration's versions and the improver in the same style as the lab. Where the lab and this brief differ, follow the brief. Include this sidenote in your plan too.

I read the lab. The build keeps its names and shapes: the rubric and the three questions for Jev word for word, a version as instructions, model and reasoning effort, the four tools `read_results`, `propose_change`, `run_evaluation` and `propose_recipe`, `HumanInTheLoopMiddleware` allowing approve and reject, `compare` and `keep_or_roll_back` with the same strict comparisons, the fields of a round's record, `difflib` for diffs, and the lab's first recipe as recipe version 1. Where the brief or the product's standards differ from the lab, I follow them:

| The lab | The product |
|---|---|
| The judge runs in the notebook, one claim at a time, with floats | A backend module, called in parallel while an evaluation finishes, with a 10 second timeout, no retries, and `Decimal` |
| The judge sees the agent's decision and rationale | It also sees the section the agent relied on |
| Versions, rounds and recipes are Python lists | Tables the backend owns; the current version is the newest one kept |
| `propose_change` saves the tool's own arguments after approval | The backend saves the proposal it recorded and the handler approved, never new text from the tool |
| A proposal outside the models allowed is refused after approval | It goes back to the improver before any handler sees it |
| `average` covers every run of a version | Only the whole-set evaluations that rounds ran |
| The budget covers evaluations and is checked in the tool | Each round's limit also covers the improver and the judge, and the backend enforces it |
| An in-memory checkpointer | A `PostgresSaver` with `durability="sync"`, so a waiting round survives a restart |
| The improver is told the claim agent sees no claims manual and no customer history | It is told what ours works from: the wording, the manual, the claim, the policy, earlier claims and its tools |

## Open questions and assumptions

### Please check these

Each has a recommendation, which I will follow unless you say otherwise.

1. **Version 1 names the old limit.** `backend/instructions/claim.md` says "A payout over $1,000 needs a handler's sign-off". Once the limit is a setting, that sentence can be wrong. I recommend changing the phrase to "over the approval limit" before seeding version 1. It is the only change to the claim agent's instructions.
2. **Your OpenRouter key may stop the live runs.** Your last run of the lab showed a limit of $1.00 a day. I expect the live runs to spend $0.50 to $0.80 (the brief says under $1). Please raise the limit, such as to $5, or ask for the live runs on a day with nothing else spent.
3. **Our claims cost more and take longer than the lab's.** The last live runs measured about $0.0019 and 71 seconds a claim at 25 agents, against the lab's $0.0004 and 5 seconds, and time varied with the wait for database connections.
   - With the lab's 25% tolerance on time, a good change may be rolled back on time alone.
   - A first round's six evaluations take about $0.29 of the $0.50 limit. Gemini 3.5 Flash Lite is estimated at five times Luna, about $0.71 for a new version's three evaluations, so at this limit a round can never try it.

   I recommend starting with the lab's values, as the brief asks, and reporting how far two identical runs differ. A handler can change them on the Settings page. Making claims faster is not in this brief, so it is not in this plan.
4. **Model prices.** The lab lists DeepSeek V4.1 Flash at $0.30 in and $1.20 out per million tokens. OpenRouter listed $0.051 and $0.567 on November 30, 2026; Luna and Gemini match the lab. I recommend today's prices in `data/models.json`, since the page shows them and the spending estimate uses them. With the lab's price, a first round couldn't afford to try DeepSeek.
5. **Reading stays open until Week 3.** The brief checks the handler on actions. The dashboard shows nothing without a sign-in, but anyone who can reach the backend can still read claims, scores and both sets' decisions, and can call the service's writes under `/api/runs`, including the one that records an approval. This is fine on your machine, and the backend still refuses a handler who may not approve. I recommend building as briefed.
6. **"The one before" on the Configuration page.** I compare each version with the version it was proposed from, which was current at the time, and label it, such as "Changed from version 1". A rolled back version 2 then doesn't appear in version 3's diff.

### Assumed

- **Setup.** The lab's setup is done: the three users exist in Supabase Auth, sign-ups are off, the project signs with ES256, and `.env` has `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` and `HANDLER_PASSWORD`. I saw the names in `.env` and the results in your notebook. Phase 1 checks a real sign-in.
- **Sign-off.** Every held payout was over the limit when decided, so signing one off needs `can_approve_over_limit`, as today.
- **The approval limit** is stored with each decision. A later change never releases a held payout or blocks one already allowed.
- **Confirmations** come before approving, rejecting, stopping a round and saving a setting. Signing off, starting a run and the appearance act at once.
- **The improver's mistakes** come from the current version's latest whole-set evaluation on the evaluation set that a round ran, so an evaluation from the Scoreboard never feeds it.
- **Scores.** A version's grade is the average over its held-out runs that have one, and it has none when no run does. If the current version has no grade, the grade counts as neither better nor worse, and the objectives still apply. Cost and time are fractions of the old value, accuracy and the grade are differences, and a score must pass the line, not touch it.
- **One of each.** A round tries at most one version and saves at most one new recipe. A rejection lets the improver propose again.
- **The estimate** uses the highest average cost per claim of any finished run on the model. It is checked once for all the evaluations a step is about to run (the missing first ones, or the new version's three). With no runs at all there is no estimate, and the limit's cutoff protects the round.
- **A spent round** also makes no more improver model calls, and finishes saying why.
- **How rounds end.** An improver that ends without evaluating an approved version has it rolled back. One that reaches its 30 model calls finishes the round. An error in its work stops the round with the reason.
- **After a stop,** the backend refuses everything the round records except the usage of model calls already made, so the round's cost stays true.
- **The claim agent's tools** read contents and sections; it has no search tool, so the improver is told what it has.
- **Rule numbers.** The brief's rules 7, 13 and 14 are Ed's. In our `docs/CODE_STANDARDS.md` they are rules 9, 10 and 13 (clients, layers, the answer key) and rule 12 (instructions).
- **Free models.** With `MODEL_NAME` set, version 1 still reads as seeded, and each run records `MODEL_NAME` at effort `default`.
- **The model check** in `docs/PROCESS.md` is covered by the brief's live runs on the default model. I add no other model run.

## Layout

### Backend

No request holds one of the 4 database connections while it waits for the judge or the agent's service. The last build deadlocked on waiting connections, and the service calls the backend back before it answers.

| Module | Its one job |
|---|---|
| `sign_in.py` (new) | Checks a token against the project's public keys and gives its email. The only place that knows the keys' address |
| `judge.py` (new) | The one call to Jev: the lab's questions, the address, the timeout, and a typed grade back |
| `grading.py` (new) | Grades an evaluation's claims in parallel: F for an undecided one, no grade for a failed call |
| `verdict.py` (new) | The rule that keeps or rolls back a version. No database |
| `spending.py` (new) | What a round has spent, what is left and what an evaluation is likely to cost. No database |
| `round_rules.py` (new) | What a round may do at each stage, and who may do it |
| `platform_settings.py` (new) | The settings, their limits and their starting values |
| `allowed_models.py` (new) | The models allowed, from `data/models.json` or `MODEL_NAME` |
| `diffs.py` (new) | Two texts to lines marked added, removed or unchanged, with `difflib` |
| `rules.py`, `scoring.py` | Gain the handler's permissions and the stored limit; the average grade and a version's average scores |
| `db.py` | Also lends a connection for part of a request |
| `routes/` | New: `handlers.py` (who is signed in), `settings.py`, `versions.py` (versions, recipes, diffs, configurations), `rounds.py` (a handler's actions and reads), `round_records.py` (the service's writes), `improver_results.py` (what the improver reads) |
| `store/` | New: `handlers.py`, `settings.py`, `versions.py` (versions and recipes), `rounds.py` (rounds, proposals, improver calls), `grades.py` |
| `*_models.py` | New `settings_models.py`, `version_models.py` and `round_models.py`, so no file passes 300 lines |
| `instructions/` | `claim.md`, and new `improver.md` (goals around the recipe) and `recipe.md` (the lab's first recipe) |

New tables: `handlers`, `settings` (one row for each change: all the values, who and when), `versions`, `recipes`, `grades`, `rounds`, `proposals`, `improver_calls`. New columns: `runs.version` and `runs.round_id`, `decisions.approval_limit`, `handler_decisions.reason` and `.reference`.

The answer key is read by `routes/evaluations.py`, `grading.py` and `routes/improver_results.py`. The last may call only one function, which returns the evaluation set and can't name another. A layout test checks both.

Imports still point one way: routes, then the rules and clients, then the store, then the database.

### Agent

| Module | Its one job |
|---|---|
| `harness/model.py` | Builds a chat model from a choice of name, effort and timeout |
| `harness/handoff.py` | Also runs any work apart from its caller, in a fresh context; a run carries extra tags and a stop check |
| `harness/approvals.py` (new) | Reads the call a paused agent waits on, and builds the approve and reject resumes |
| `harness/locks.py` | Also "one stretch of work at a time", which can say what is running |
| `undercover/backend_connection.py` (new) | Talks to the backend: the address, the send, refusals and safe ids. Shared by the two clients |
| `undercover/backend.py` | The claim agent's and dispatcher's client. No operation of it reads a score or a handler's decision |
| `undercover/improver_backend.py`, `improver_records.py` (new) | The improver's client and its answers |
| `undercover/claim_agent.py`, `claim_graph.py` | Build from the run's version and stop before a model call once asked. The graph and tools are unchanged |
| `dispatcher.py` | Records the version; skips claims once stopped |
| `improver.py` (new) | Builds the improver: its model, instructions, four tools and middleware |
| `round_work.py` (new) | A round's stretches of work: the first evaluations, running the improver to its next pause, a version's evaluations, the end |
| `service.py` | The routes, and the one-run rule |

The improver is the sixth part: `improver.py` and `round_work.py`. Order: entry point, improver, dispatcher, product, harness. `improver.py` is handed the function that evaluates a version, so it doesn't import the dispatcher. Only these two modules import the improver's client.

### Dashboard, tests and data

| Module | Its one job |
|---|---|
| `session.ts` | Signs in and out and gives the access token. The only module that imports `@supabase/supabase-js` |
| `http.ts` | Sends the token with each action |
| `settings.ts`, `versions.ts`, `rounds.ts` | The backend's calls and types for each |
| `appearance.ts` | Light, dark or the computer's, remembered in the browser |
| `PageHeader.tsx`, `StatusPill.tsx`, `LoadState.tsx`, `ConfirmDialog.tsx`, `DiffView.tsx`, `NotAllowed.tsx` | Shared pieces every page is built from |
| `SignInPage.tsx`, `ConfigurationPage.tsx`, `SettingsPage.tsx`, `ImprovementPage.tsx` | The new pages. `InstructionsPage.tsx` goes |
| `RoundPanel.tsx`, `ProposalPanel.tsx`, `RoundsTable.tsx`, `ScoreChart.tsx` | The parts of the Improvement page; the chart is plain SVG |
| `styles/` | `styles.css` split by job: colors and themes, layout, tables, controls |
| `e2e/stand-in-auth.ts`, `stand-in-judge.ts` (new) | Stand-ins for Supabase Auth and Jev |
| `data/settings.json`, `data/models.json` (new) | The settings' starting values; the models allowed and their prices |

### The API

Handler actions need a sign-in. Those marked **senior** also need a handler who can sign off over the limit.

| For | Operations |
|---|---|
| Handlers | `GET /api/me`; `POST /api/claims/{id}/sign-off` (**senior**, no body); `POST /api/dispatches` and `/api/evaluations`; `PUT /api/settings` (**senior**); `POST /api/rounds`, `/api/rounds/{id}/stop`, `/api/rounds/{id}/proposals/{number}/approve` and `/reject` (all **senior**) |
| Dashboard reads | `GET /api/settings` (with its history and the models), `/api/versions`, `/api/versions/{n}/diff`, `/api/recipes`, `/api/recipes/{n}/diff`, `/api/rounds`, `/api/rounds/{id}` |
| Claim agent | `GET /api/configurations/current` and `/api/runs/{run_id}/configuration`: version, instructions, model and effort, and no score |
| Service, open until Week 3 | Under `/api/runs/rounds`: create, stage, proposals, a decision on a proposal, the version and the recipe from an approved one, the evaluation plan, the verdict, model calls, finish, stop those left mid-work, and `GET .../{id}/results` for the improver. Also `GET /api/instructions/improver` |
| Removed | `GET /api/instructions/claim`, `GET /api/handlers` |

Every operation keeps an `operation_id`, a one-line docstring and no optional inputs. Each phase that changes the API saves the new `backend/tests/openapi.json`.

## Phase 1: sign-in and the page frame

**What it builds.** Signed-in handlers, and the frame every later page is built in.

- `uv add "pyjwt[crypto]"` and `npm install @supabase/supabase-js`.
- `data/handlers.json`: Marcus Oyelaran and Priya Raman get `can_approve_over_limit: false`. Seeding fills a `handlers` table, emails included.
- `sign_in.py` checks the token with `PyJWKClient` at `/auth/v1/.well-known/jwks.json` under `VITE_SUPABASE_URL` (read once), audience `authenticated`, with an expiry required. A missing or bad token gets 401; a good token whose email is no handler's gets 403.
- The sign-off takes no body and records the signed-in handler. Starting a dispatch or an evaluation needs a sign-in.
- Dashboard: a sign-in page with `signInWithPassword`, a header with the handler's name, role and Sign out, navigation that shows where you are, and the shared pieces: a page header that says what the page is for, status as a color and a word, and loading, empty and error states. A held payout shows a Sign off button, or says why this handler can't.
- `npm run dev:dashboard` becomes `vite dashboard --mode dotenv`. Only that mode reads `.env` from the repo root (`envDir: false` otherwise), so no test reads it. (The plan first said `--mode local`, a name Vite refuses.)
- End-to-end: the Auth stand-in signs ES256 tokens with its own key, serves the public key and answers cross-origin checks. A setup step signs in once; every spec uses it.

**Why this way.** The brief starts here so that nothing is built twice. The shared page pieces come now for the same reason; Phase 6 brings the older pages up to them.

**Success criteria**

- [x] A test walks every operation that writes. Each is either on a written list of the agent's operations or refuses with no token, an expired one, one signed by another key and one for another audience, saving nothing. (`backend/tests/test_sign_in.py`, which also tries a token with no expiry and one that isn't a token)
- [x] A signed-in email that is no handler's gets 403.
- [x] A sign-off as Marcus Oyelaran gets 403 with the reason and saves nothing. As Dana Whitfield it records her name, and the agent is told, as today. (`test_sign_off.py`)
- [x] Vitest: the sign-in page (including a wrong password), the header, the token sent with each action, and the note for a handler who can't sign off. A test fails if any other module imports Supabase. (58 tests pass; `session.test.ts` guards the import)
- [x] Playwright: every spec signs in; signing out returns to the sign-in page; every page address shows it when signed out. (24 pass)
- [x] By the Playwright MCP server, with the real Supabase Auth and a local SQLite backend: Dana Whitfield and Marcus Oyelaran sign in with `HANDLER_PASSWORD`, a held payout is signed off by Dana, and Marcus is told why Marcus can't. The password goes into the form only. (done on November 30: Marcus saw why Marcus can't, Dana signed off `CLM-1001` for $1,500.00. The password was read from a temporary ignored file into the form, then the file was deleted)
- [x] The new `backend/tests/openapi.json` is saved.
- [x] `npm run check` passes with `.env` moved out of the way. (294 Python, 58 vitest and 24 Playwright tests)

## Phase 2: the configuration's versions and the Settings page

**What it builds.** Versions of the configuration, runs that record them, settings in the database, and their two pages.

- Seeding makes version 1 from `claim.md` with `openai/gpt-6-luna` at low effort, recipe version 1 from `recipe.md`, and the first settings from `data/company.json` and `data/settings.json`: floors of 0.60 accuracy and 1.0 grade; noise of 0.1, 0.15, 15% and 15% and tolerance of 0.1, 0.15, 100% and 25% (accuracy, grade, cost, time); a $0.50 round limit; 25 agents.
- Each version records what changed (instructions, model, effort), the reason, who proposed it, who approved it, when, and the version it came from.
- A dispatch, an evaluation and the command line use the current version. The dispatcher records the version with the run; the claim agent fetches the run's configuration and builds its model from it. `MODEL_NAME` still wins. No effort is recorded as `default`, so `none` stays a real level.
- The approval limit is read from the settings everywhere and stored with each decision, which the payment rule then uses.
- `GET /api/versions` and the diffs. Held-out scores appear once rounds exist (Phase 4); until then the page says no round has scored the version.
- **Configuration page** in place of Instructions: the current version, every version, and what any one changed.
- **Settings page:** every setting, who changed it and when, the models allowed with efforts and prices, and the appearance. Saving asks for confirmation; a handler who may not change them is told why. The colors come from an attribute on the page, which "same as the computer" leaves to the system.

**Why this way.** Rounds, the judge's pages and the improver all read versions and settings, so these come first. Storing the limit with the decision is what makes "a new limit applies to the decisions recorded after it" true.

**Success criteria**

- [x] After a seed, one version holds the file's text, Luna and low; one recipe holds the lab's text; the settings match the lists above and name no one. (`test_versions.py` and `test_settings.py`)
- [x] A dispatch and an evaluation each record their version, and a stub shows the claim agent was given that version's instructions, model and effort. With `MODEL_NAME` set, the run records it at `default`. (`agent/tests/test_versions.py`)
- [x] With the limit changed to $500, the next $800 approval waits for a sign-off. An $800 approval recorded before the change is paid, and a payout held under the old limit stays held after the limit is raised. (`test_settings.py`)
- [x] A settings change as Marcus Oyelaran gets 403 and changes nothing. As Dana Whitfield it records her name and the time. Values outside their ranges get 422. (`test_settings.py`)
- [x] Neither configuration operation returns a score, and `/api/instructions/claim` is gone.
- [x] With `MODEL_NAME` set, the models allowed are that model alone, at `default` and a price of 0.
- [x] A diff test checks added, removed and unchanged lines against a pair worked out by hand. (`test_versions.py`)
- [x] Playwright: change a setting through the confirmation, switch to dark and back, reload and find it remembered; the Configuration page shows version 1. (`e2e/settings.spec.ts` and `configuration.spec.ts`)
- [x] The new `backend/tests/openapi.json` is saved.
- [x] `npm run check` passes. (79 vitest and 27 Playwright tests, and the Python checks at the commit)

## Phase 3: the judge

**What it builds.** A grade for every claim of an evaluation.

- Seeding stores each label's `reason` and `reference`.
- `judge.py` calls `typesafe/jev-1.13` through `openrouter`'s Decisions endpoint with the lab's rubric and questions. Its state is `handler` (decision, reason, reference) and `agent` (decision, `rationale`, section), keeping the lab's keys so its questions work as written. The address comes from `JUDGE_URL` (default `https://openrouter.ai`), read once and passed as `server_url` on each call, with `timeout_ms=10_000` and `retries=None`.
- The score is Jev's `score`. The letter is the level with the highest probability. The two checks are kept as probabilities and shown as yes from 0.5.
- Finishing an evaluation grades its claims in parallel: it reads them, gives the connection back, calls the judge, then saves. An undecided claim gets F and 0 without a call. A failed call leaves the claim not graded. With `MODEL_NAME` set the judge isn't called. A stopped evaluation isn't graded.
- The average grade joins the measures, and the judge's cost is kept with the evaluation, apart from the claim agent's.
- The Scoreboard gains the grade and the version; an evaluation's page gains each claim's grade, the two checks and the judge's cost.

**Success criteria**

- [x] The letter is the most likely level: score 1.6 with probabilities 0.1, 0.5, 0.1 and 0.3 reads C, not B. (`test_judge.py`)
- [x] An undecided claim is graded F with no call. Grades of 3 and 1 beside an ungraded claim average 2.00. An evaluation with no graded claim has no grade. (`test_judge.py`)
- [x] Against a local stand-in, the real client sends the three questions to `JUDGE_URL`, gives up after 10 seconds, calls once only, and finishing 25 slow claims stays under 20 seconds with them all not graded. (`test_judge.py`, against `backend/tests/stand_in_judge.py`; the run took 10 to 20 seconds)
- [x] While an evaluation is being graded, other requests are answered: no connection is held during the calls. (`test_judge.py`: no connection is open as each call reaches the judge, and a read made during the calls is answered)
- [x] The judge's cost is on the evaluation and not in its cost per claim. (`test_judge.py`)
- [x] No operation the claim agent calls returns a reason or a reference. (`test_judge.py` searches the replies for every reason)
- [x] Playwright: with the judge's stand-in, a finished evaluation shows its average grade, each claim's grade and the checks. (`e2e/scoreboard.spec.ts`, with the stand-in on port 8006 (Windows holds 8005 here))
- [x] The new `backend/tests/openapi.json` is saved.
- [x] `npm run check` passes. (80 vitest and 27 Playwright tests, and the Python checks at the commit)

## Phase 4: the improver

**What it builds.** Rounds in the backend, the improver in the agent, and the one-run rule across both.

### How a round runs

| A handler | The service, holding the one-run lock | Where the round then waits or ends |
|---|---|---|
| Starts it | Records the round; runs any missing first evaluations (one on the evaluation set, two on held-out); runs the improver | A change waiting, or finished with no version tried |
| Rejects the change | Records it; resumes the improver with the reason | A change waiting, or finished |
| Approves the change | Records it; resumes: the version is saved, evaluated three times and judged by the rule; the improver goes on to its recipe | A recipe waiting, or finished |
| Approves or rejects the recipe | Records it; resumes | Finished, or a recipe waiting again after a rejection |
| Stops it | The backend marks it stopped and tells the service, which starts no more claims or model calls | Stopped, once the work in hand ends |

Stages: `first_evaluations`, `improving`, `change_waiting`, `evaluating`, `verdict`, `recipe_waiting`, `finished` and `stopped`. The progress "1, 2 or 3 of 3" is counted from the round's evaluations. Recording a decision moves the round out of waiting at once, so a restart finds either a round that waits (it survives) or one mid-work (it is stopped).

### In the backend

- Only one round is open. It copies the recipe version, the improvement settings and the current version when it starts.
- A round's evaluations are recorded with the round and the version under test, which for the first ones is the current version.
- A proposal is recorded and waits. An approval or rejection names the proposal, so a handler can't approve one they haven't seen. The version or recipe is made from the approved proposal.
- **The rule.** A version is kept when it meets both floors on its held-out average, at least one measure improves by more than its noise and none gets worse by more than its tolerance. It is rolled back otherwise, without a grade, or if any of its three evaluations was stopped or never ran. Worked by hand with the starting settings:

  | | Accuracy | Grade | Cost per claim | Time per claim | Verdict |
  |---|---|---|---|---|---|
  | Current | 0.64 | 1.20 | $0.0020 | 60 s | |
  | New A | 0.80 | 1.30 | $0.0030 | 70 s | Kept: accuracy improved (over 0.74); cost +50% and time +17% are within tolerance |
  | New B | 0.80 | 1.30 | $0.0030 | 76 s | Rolled back: time is over 75 s |

- **The limit.** A round's cost is its improver calls, its evaluations' model calls and their judge calls. The evaluation plan is refused when claims times the highest cost per claim is more than what is left; a model with no runs takes the current model's, times the larger of the two price ratios. Once the limit is spent, starting a claim of the round's evaluations is refused, and an evaluation that finishes with claims never started is marked stopped.
- **Stopping** marks the round and its running evaluation stopped. Everything the round records is refused after that, except the usage of calls already made. A stop after the verdict keeps it.
- **The improver's results:** the current version; its scores on both sets; from its latest round evaluation on the evaluation set, the wrong claims and the five right ones with the lowest grades, each with the agent's and the handlers' answers, reason and reference, the grade and the two checks; earlier rounds; the floors, noise, tolerance and rule; what is left; and the models allowed. From the held-out set, scores only.

### In the agent

- `improver.py`: `create_agent` on Luna at medium effort (or `MODEL_NAME`), its instructions from `improver.md` around the recipe. The wrapper says what the claim agent works from and that a change never names a claim.
- Middleware: `HumanInTheLoopMiddleware` on the two propose tools, with `when` letting a proposal that isn't allowed (a model or effort outside the list, or a second one) through to the tool, which sends it back without saving anything; `ModelCallLimitMiddleware` at the claim agent's 30 calls for the round's thread; a retry for a busy model; `parallel_tool_calls=False`; and each call's `usage.cost` recorded with the round.
- `run_evaluation` runs the three evaluations through the dispatcher in a fresh context, with the round's agents at once, and returns the verdict and scores only: never the dispatcher's lines, which name the held-out copies.
- The improver's checkpointer is a `PostgresSaver` of its own on the process's pool, saving with `durability="sync"`. The round's id is new each time, and is its thread id and Langfuse session; its evaluations' claims are tagged with it as well as their run.
- `service.py` takes the one-run lock for dispatches, evaluations and each stretch of a round, and a refusal names what is running. A round's own evaluations are part of its stretch. A sign-off's resume stays outside the lock. For an approval or rejection it takes the lock, records the decision, then resumes, so a refusal records nothing. At startup it marks runs and mid-work rounds stopped.
- The backend passes starts and decisions to the service with the handler, passes refusals back, and records nothing of its own.

**Why this way.** Rules that protect the business (what is saved, what is kept, what is spent) live in the backend, where the improver can't change them and where one test suite proves them. The service only moves the work along.

**Success criteria** (all on a stub model and a stub judge)

- [x] A version is kept (New A) and one rolled back (New B), with the measures above worked out by hand; one with no grade is rolled back; one that misses a floor is rolled back. (`test_verdict.py` with New A and New B, and `test_rounds.py` through the API)
- [x] A version's scores count only whole-set evaluations its rounds ran: a Scoreboard evaluation and a tiny one change nothing. A second round doesn't repeat evaluations the current version has. (`test_rounds.py`)
- [x] The improver's results hold nothing from the held-out set but its scores: a test searches the whole reply for every held-out claim id, copy id, reason and reference, and so for `run_evaluation`'s reply. (`test_improver_results.py` and `agent/tests/test_improver.py`)
- [x] A proposal changes nothing until approved. A rejection's reason reaches the model. A proposal outside the models allowed goes back to the model and is never recorded. (`test_rounds.py` and `test_improver.py`)
- [x] An approval while a dispatch runs is refused, naming it, and records nothing. (`test_service_rounds.py`)
- [x] An evaluation that would pass the limit is refused and the version rolled back. One cut short by the limit starts no more claims and shows as stopped. A spent round makes no more improver calls. (`test_rounds.py` and `test_improver.py`)
- [x] A stopped round leaves the current version as it was, starts no more claims or model calls, and frees the lock. Stopped after the verdict, a kept version stays current. (`test_rounds.py`, `test_improver.py` and `test_service_rounds.py`)
- [x] A round keeps its settings when they change mid-round, and so does its recipe version. (`test_rounds.py`)
- [x] A round waiting for approval survives a new service on the same saver and finishes; one mid-work is marked stopped. (`test_improver.py` carries a waiting round on in new objects on the same saver; `test_rounds.py` covers the restart)
- [x] A round in which the improver proposes nothing finishes with no version tried. (`test_improver.py`)
- [x] The improver stops at 30 model calls. Its claim graphs save nothing into its thread. (`test_improver.py`: every checkpoint of the round's thread is its own)
- [x] A round's evaluations record the version under test, and its claim agents are built from it. (`test_improver.py`)
- [x] While a round waits for a handler, a dispatch and an evaluation run. (`test_service_rounds.py`)
- [x] The claim agent still can't reach the scores or decisions: its client has no such operation, and only the improver imports the improver's client. (`agent/tests/test_layout.py`)
- [x] The improver has exactly four tools, and its client has no operation that changes the settings, the models allowed, the evaluation sets or the judge. (`test_improver.py` and `test_layout.py`)
- [x] Marcus Oyelaran is refused starting, stopping, approving and rejecting. (`test_rounds.py`)
- [x] `improver.md` and `claim.md` stay under 400 words with no numbered steps and no tool names; `recipe.md` may list steps. (`test_instructions.py`)
- [x] The new `backend/tests/openapi.json` is saved.
- [x] `npm run check` passes. (453 Python tests at 99% coverage)

## Phase 5: the Improvement page

**What it builds.** The page the managers will judge the improver by.

- The open round at the top: its stages in order with the current one marked and the count of evaluations; its settings, recipe version and cost so far; Start or Stop.
- A waiting proposal: the diff, the model and effort before and after, the reason, Approve and Reject. Rejecting asks for a reason in the dialog; both confirm.
- A verdict: kept or rolled back, why, and the held-out scores before and after.
- The rounds, newest first, with the version tried, recipe version, reason, scores before and after, verdict, who approved or rejected what and when, and cost.
- A chart in SVG of the held-out accuracy and grade of each version tried, with the floors, in the brand's colors. I will load the `dataviz` skill before drawing it.
- The recipe's versions, opened in the same diff view as versions. The Configuration page now shows each version's held-out scores.
- It polls every 2 seconds while a round works, keeps its layout as it does, and has loading, empty and error states that say what to do.

**Success criteria**

- [x] Vitest: each stage, both kinds of proposal, a rejection without a reason (the button stays off), a kept and a rolled back round, a round with no version tried, the empty and error states, and the view of a handler who may not act. (`ImprovementPage.test.tsx`)
- [x] Playwright: Dana Whitfield starts a round; the test plays the service through the API; Dana approves the proposal through the dialog; the page shows the approval, the verdict and the cost. The agent's stand-in records the decision as the service would. Marcus Oyelaran sees the same round with the reason Marcus can't act. (`e2e/improvement.spec.ts`)
- [x] By the Playwright MCP server on local data: nothing moves between two refreshes of a working round (the same heights and positions). (done on a local database with the stand-ins: 32 elements kept their size and place while the count went from 1 to 2 of 3 and the cost rose)
- [x] `npm run check` passes. (102 vitest and 28 Playwright tests, and the Python checks at the commit)

## Phase 6: the look of the whole dashboard, the documents and the live runs

**What it builds.** One standard across every page, the documents, and proof on the real services.

- Queue, claim, Scoreboard and evaluation pages get the shared page header and spacing, navigation state, aligned tables with numbers on the right and units, status as a color and a word, matching buttons, and the same loading, empty and error states. Nothing about how they work changes.
- Update `docs/SPEC.md` (the limit as a setting, who sees the decisions, sign-in, the improver, what the team needs to see), `TECH_STACK.md`, `PROCESS.md`, `CODE_STANDARDS.md` (rules 9, 10 and 13), `STATUS.md` and `data/README.md`.
- The live runs: check the key's remaining credit, then `npm run seed` once (it erases the runs now in Supabase), `npm run dev`, and only the brief's runs. If the Playwright browser can't load `localhost:5173` again, I will watch through a second Vite server on `127.0.0.1`.

**Success criteria**

- [x] Signed in as Dana Whitfield, two rounds run from the Improvement page: the first proposal rejected with a reason, the next approved, and the rest approved. Each shows on the page as it happens, then its scores before and after, verdict and cost. If the improver proposes nothing more, I report that and add no run. (done on November 30: Dana rejected the first proposal as too long, with a reason, approved the shorter one that followed and everything after. Round 1 rolled version 2 back, with no measure past its noise, for $0.2916; round 2 kept version 3, cost per claim down 15.1%, for $0.1346)
- [x] The Configuration page shows the versions and their diffs. (versions 1 to 3 with their statuses and held-out scores, and the diffs of 2 and 3)
- [x] Langfuse's API finds each round's improver traces in one session. (`round-81795610` with 4 traces and `round-c5bad951` with 3, each in one session named for the round, and their claims tagged with it)
- [x] I report how far version 1's two held-out runs differed on accuracy, grade, cost and time, beside the noise and tolerance. (8 points of accuracy against a noise of 10 and a tolerance of 10; 0.08 of a grade against 0.15 and 0.15; 0.6% of cost against 15% and 100%; 1.6% of time against 15% and 25%)
- [x] A dispatch at 25 runs on the current version. Marcus Oyelaran can't sign off its held payout or change a setting; Dana Whitfield signs it off and it is paid. (25 claims on version 3 in 2 minutes 23 seconds, 3 payouts held. Marcus was told why and got a 403 for both; Dana signed off `CLM-1003` for $3,750.00 and the page showed it paid after 5.8 seconds)
- [x] Screenshots of every page (sign-in, queue, claim, Scoreboard, evaluation, Improvement, Configuration, Settings) in light and dark mode at 1366 by 768. A fresh subagent reviews them once, as a senior product designer would, against `docs/BRAND.md` and point 8 of the brief, and I fix what it finds. (the review gave 30 findings and one in the CSS, all fixed except one: the agent's own step "Paid $3750.00." keeps its figure, since it comes from the claim graph, which the brief leaves as it is. The dark, loading, empty, failed and waiting-proposal states it hadn't seen I checked afterwards, with the replies stood in by Playwright)
- [x] I report what the live runs spent, which should be under $1. ($0.4738: $0.4636 for the claim agents, $0.0036 for the improver and $0.0066 for the judge, matching the OpenRouter key's usage for the day)
- [x] The documents describe the product as it is, `docs/STATUS.md` included.
- [x] `npm run check` passes with `.env` moved out of the way, then put back unchanged. (453 Python tests at 99% coverage, 111 vitest and 28 Playwright tests, and `.env` put back with the same checksum. A first run found an end-to-end test still reading the columns the review moved, and a rerun found another at its 30 second limit; that one now sends fewer writes, with the limit unchanged)

## Phase 7: review

Read the whole diff as a reviewer would, fix what I would ask to change, and tick each check from `docs/CODE_STANDARDS.md` with what shows it.

- [x] **1. Simple.** Every new module in the layout is used, and any added beyond it has a stated reason. Search for each new name's callers. (every new module is imported. Added beyond the layout: `result_models.py`, `routes/round_evaluations.py` and `store/proposals.py`, each to keep its neighbor to one job under 300 lines; the dashboard's `SettingsForm`, `settingFields`, `RecipeHistory`, `ScoresTable`, `useAction` and `me`, each a part of a page; `diffWords.ts`, which the design review's diff finding needed; and the tests' stand-ins and sign-in setup)
- [x] **2. Comments only when necessary.** Read the diff's comments; each says why. (read every added comment: each says why, or what a name holds)
- [x] **3. Concise, no emojis, no README.** Search the diff for emojis and for `README.md`; only `data/README.md` changed. (no emoji in the added lines, and `data/README.md` is the only README changed)
- [x] **4. Not over-defensive.** Search the diff for `except` and `catch`; each is listed with the failure it handles. (a half-formed proposal goes back to the improver; a refused plan finishes its round; a failed round is stopped with the reason; a refused or failed start gives the one-run place back; a backend not yet up is asked again; a busy model or a stop leaves a claim in progress; any other claim failure is recorded; an unreachable agent's service gives 503; a judge's failure leaves a claim ungraded; unreachable keys give 503 and a bad token 401; the dashboard shows a refusal and tries a failed load again)
- [x] **5. uv.** Search for `python3` and bare `python ` in scripts and documents. (the only match is this line of the plan)
- [x] **6. TypeScript strict, no `any`.** `npm run check:ts`; search for `any`. (`npm run check:ts` passes with 111 tests; no `any`)
- [x] **7. Money.** Search for `float` and `Number(`; no amount, cost or score is held in a float after it arrives. (no Python float added. `Number` turns whole units into chart positions, a route's version number and a count of agents into integers, and time into whole milliseconds; a typed setting is compared with its range and kept as text)
- [x] **8. One job per module, under 300 lines.** `test_layout.py` in both parts; list the longest files. (both layout tests pass; the longest source files are `agent/service.py` (269), `backend/schema.py` (261) and `backend/run_models.py` (250))
- [x] **9. Say each thing once.** Search for each new path, address, environment variable and constant. Only the two agent clients name backend paths, and one dashboard module imports Supabase. (found `MODEL_NAME` read in two backend modules and made `allowed_models.free_model()` the one place; backend paths appear only in the two agent clients, and `session.ts` alone imports Supabase)
- [x] **10. Layers point one way.** The layout tests, with the improver as the sixth part. (both layout tests pass)
- [x] **11. Typed answers.** Search outside the clients for URLs, response objects and status codes. (addresses, responses and status codes appear only in the clients and the route declarations)
- [x] **12. Instructions are goals and limits.** `test_instructions.py` covers `improver.md`; read it and `claim.md`. (`test_instructions.py` passes; `improver.md` and `claim.md` read as goals and limits)
- [x] **13. The answer key.** The layout test names its three readers; search `agent/` for any read of the held-out set. (the layout test names the three readers; `agent/` knows the held-out set only as a set's name and its scores)
- [x] `git log` shows a commit for each phase, with your uncommitted files left alone and nothing pushed. (a commit for each phase from `e2908b6`, with a second for what Phase 6's design review found; your uncommitted files are as they were, and no commit of this build is on a remote)
- [x] `npm run check` passes, and I report the results. (453 Python tests at 99% coverage, 111 vitest tests at 99% of lines and 28 Playwright tests, with `.env` moved aside and put back unchanged)
