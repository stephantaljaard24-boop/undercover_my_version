# Cleaning up the harness build for production

From the forward deployed engineer, after reviewing the harness build (`docs/HARNESS.md`, `docs/PLAN_HARNESS.md`).

## Where we're heading

The pilot is becoming a production product, and this code is going into a pull request that other engineers will read and maintain. The harness build works and passes every check, but on review it is not code we would put our name to. It was built one phase at a time, each phase added to what was there, and nobody stepped back to look at the whole. We want that look now, and we want the documents fixed so the next build does not repeat it.

## What the review found

These are the problems from the review. They are the starting point, not the full list: confirm each one against the code before you act on it, and say so where one is wrong or already fine.

1. **Hard-coded URL strings.** More than 20 backend paths are written out as string literals in `agent/main.py`, `agent/queue_run.py`, `agent/runner.py` and `agent/tools.py`, and the backend's address and the OpenRouter address are in there too. A quick count of lines with `/api/` or a host name gives about 25. The same path appears in more than one place.
2. **Several ways to call the backend.** The agent code opens an `httpx` client in one place and passes it around, opens its own in another, and calls `client.get`, `client.post` and `client.put` directly about 20 times. Each caller decides for itself how to handle a refusal, a failure and the response body (`reply_of`, `.json()`, `.text`, `is_error`, `is_success`). There is no single, typed way to ask the backend for something.
3. **The modules are organized by accident.** `agent/queue_run.py` and `agent/runner.py` import from `agent/main.py`, so a module named `main` is a library the others depend on. `agent/main.py` holds the model setup, the retry and limit middleware, the stream-to-steps conversion and the single-claim run. `backend/main.py` is 396 lines holding the app, every route, all the SQL, the status rules and the approval limit, with the same lookup SQL written out several times and an integer turned into a string to fit a helper. No file is named for what it is.
4. **The harness is mixed with UnderCover.** The parts that would be the same for any agent (building an agent with retries and a call limit, turning messages into steps, running it on a prompt, the to-do list tool, the run's cap and lock) sit in the same files and functions as claims, policies, payouts and the backend's routes. Someone reading the code cannot tell what is the harness and what is the business.
5. **The instructions are scripts.** `backend/instructions/claim.md` (about 900 words) and `queue.md` (about 450 words) are numbered, step-by-step procedures: "1. Read the claim… 2. Look at the contents… 6. Finish with one sentence". They also repeat rules that already live in the policy wording and the claims manual (the payout steps, the checks, when to approve, decline or refer). An agent should be given a goal, the limits it must respect and what a good result looks like, and then choose its own steps. A fixed script is the old workflow written as prose, and it fights the point of the harness.

## What we want

1. **Confirm and explain.** For each problem above, say whether it exists and show where. Look for others of the same kind. Then work out how it was allowed to happen: read `docs/PROCESS.md`, `docs/CODE_STANDARDS.md`, `docs/HARNESS.md`, `docs/PLAN_HARNESS.md` and the commits (`git log`, `git blame` on the agent files), and name the specific gap in each document, not "we should have been more careful". Include why the checks (ruff, pyright, ESLint, tsc, coverage) all passed.

2. **Fix the agent.**
   - **One way to call the backend**, in one place. Every path and the backend's address are written once. The tools, the runner and the queue agent ask for what they want in the product's own terms (a claim, a policy, record a decision, start a run) and never see a URL, a client or a status code. How the backend is reached can then change in one file. Keep the tools' refusals coming back to the model as text, as they do now.
   - **A clear module layout** with no module named `main`, one job per module and a one-way dependency: the entry point depends on the product code, and the product code depends on the harness, never the other way round. Nothing imports from an entry point.
   - **The harness separated from the business.** The harness is the part that would run any agent: the model, the middleware, running an agent and streaming its steps, and the to-do list and run bookkeeping. It knows nothing about claims. The UnderCover side holds the backend client, the claim tools, the queue tools and what happens to a claim when it fails. A new reader should be able to open the harness and understand it without knowing what an insurance claim is.
   - **Instructions as goals.** Rewrite both sets of instructions to say who the agent is, what it is trying to achieve, the rules it must never break (the wording first, sign-off over $1,000, decide and pay once, a claim that is not waiting is left alone, the cap), how to tell when it is done, and what the summary and the explanation should contain. Do not number the steps. Do not tell it which tools to call in which order. Point it at the policy wording and the claims manual for how to decide a claim instead of restating them, and write from those two documents, never from `data/evals/`. They should be much shorter.

3. **Look for the same problems in the backend and the dashboard.** Review `backend/` and `dashboard/src/` against the same list: repeated literals and SQL, more than one way of doing one thing, files that do more than one job, rules written in more than one place, and anything a reviewer would ask to change in a pull request. From a first read, the backend looks like it has the same problems as the agent (everything in `backend/main.py`), and the dashboard looks cleaner, so fix what is wrong and leave what is fine, and say which is which. We want clean, idiomatic code for a pull request, and not changes for their own sake.

4. **Restart after fixing.** Stop everything and start it again from a clean state: reseed, `npm run dev`, and a run capped at five claims on the default model. Check the dashboard in the browser with the Playwright MCP server.

5. **Make sure it does not happen again.** Update `docs/PROCESS.md` and `docs/CODE_STANDARDS.md` so that a future build, planned and built by an agent working to these documents, would not produce this code. Tell us how you did it: for each gap you found in step 1, which change to which document closes it, and why you think it will hold. Prefer a rule an agent can check over a wish, and a check that fails over a sentence that asks. Where a rule can be made mechanical in the existing tooling, such as a test that the harness imports nothing from the product, propose it, but remember the rule that thresholds and checks are never lowered or turned off. Keep both documents short, in the voice they already have.

## What stays the same

- What the product does. The routes, their `operation_id`s and their responses, the dashboard's screens, the rules in `docs/SPEC.md` and the behavior in `docs/HARNESS.md` all stay. This is a restructure, so the OpenAPI document should come out the same, and the existing tests should still pass with only their imports and set-up changing.
- The tech stack: LangChain's `create_agent`, FastAPI and SQLite, React. No new framework.
- No new features, and nothing for a later day.
- Tests never call a model.

## What done looks like

- `npm run check` is green, with no threshold lowered, no rule turned off and no file excluded.
- No backend path or host name is written more than once in the agent code, and none is outside the one module that talks to the backend. Show the search that proves it.
- The agent's module layout is written down in `docs/TECH_STACK.md` and `docs/STATUS.md`, with the harness and the UnderCover side named. Nothing imports from an entry point, and a test or check keeps the harness from importing the product.
- `backend/` is split by what each part does, the duplicated SQL and rules are in one place each, and the OpenAPI document is unchanged.
- Both instructions are goals and limits, not procedures, and are visibly shorter. Show the before and after word counts.
- After reseeding, a run capped at five claims on the default model works five claims on its own, and you report what it decided next to the last hand check in `docs/STATUS.md` (CLM-1001 approved for $420.00 and paid, CLM-1008 and CLM-1011 approved and waiting for sign-off, CLM-1018 referred, CLM-1010 declined). Those results are not an answer key. If a decision differs, say which and why you think so, without opening `data/evals/`.
- `docs/PROCESS.md` and `docs/CODE_STANDARDS.md` are updated, and your report explains how, as step 5 asks.
- `docs/STATUS.md` and `docs/TECH_STACK.md` describe the product as it now is.

## Planning

Follow `docs/PROCESS.md`, but write this plan to `docs/PLAN_HUMAN_REVIEW_HARNESS.md` and tick it off there. Start the plan with the findings from step 1 (confirmed, wrong or new, and how each came about), then the proposed layout for the agent and the backend, with the reason for each cut, so I can review the structure before any code moves. Then plan the phases. A restructure is risky to do in one go: keep the tests green at the end of every phase. Stop after the plan and wait to be asked to implement it. For any live run with the real model, reseed first and cap the run at five claims.
