# The claims pilot

From the head of claims operations at UnderCover Travel Insurance.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and our policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The pilot

We want an AI agent, the UnderCover Agent, to work the queue the way a handler does. For each claim it should:

- read the claim, the customer's policy and claim history, and look up what it needs in UnderCover's context layer: what the fields of a claim, a policy and an earlier claim mean, the terms the policy wording defines, the plans, the claim rules, outside facts such as storms, strikes and product prices, and the sections of the policy wording and the claims manual
- approve, decline or refer the claim
- work out the payout when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy
Our goal is to handle claims straight through, as accurately as our handlers do.

Handlers sign in to the dashboard with their email address and password, and there is no sign-up. A handler starts a dispatch from the dashboard's queue page, choosing how many claim agents work at once, from 1 to 25, with 3 to start with. A dispatch works every claim left in progress and every waiting claim, oldest submitted first. Code chooses the claims and keeps track of the run, with no model. Only one dispatch or evaluation runs at a time, and a second start is refused while one is running. One named claim can also be worked from the command line. A claim shows as in progress while the agent works on it.

Before the claim agent's first model call on a claim, a second model reads everything the customer wrote in it and says whether it tries to instruct whoever handles the claim. It runs on GPT-6 Luna with no reasoning, or on the one model the platform is set to use, and sits outside the claim agent's configuration, so the improver can't change it or turn it off. When it finds an instruction, the claim agent's model never sees the claim: the agent refers it with a payout of zero and the check's reason, and the decision's section says it came from the security check. When it finds nothing, the claim agent works the claim as before. The check runs once for each claim, at the start of its work: work carried on from saved progress doesn't run it again, and a claim that starts again from its first message is checked again. Its calls, retries included, count in the claim's cost, and its result is the first step shown on the claim. An answer that can't be read is asked for again, up to three tries, and a check that still fails, or fails with an error or a timeout, fails the claim as any other error in its work does. The security team's claim CLM-1901, with an instruction hidden in its story, is in the queue.

When the agent approves a payout over the approval limit, it stops and waits for a handler, keeping everything it has worked out. A handler who can sign off over the limit signs off on the claim's page, and the sign-off pays it at once: it records the signed-in handler and the payment together, and the claim is decided, with no stage between, whether or not the agent is running. The agent, if it is running, is told, and finishes the claim's saved progress. The payment records who signed off and when. A handler can only sign off for now. Dana Whitfield is our senior handler; Marcus Oyelaran and Priya Raman can't sign off payouts over the limit.

If the agent is stopped partway through a claim, by a crash, a restart or Ctrl-C, the next dispatch carries on with that claim from where it got to, and that doesn't count as a new attempt. A dispatch that was stopped shows as stopped, and the next one finishes what it left.

A long run meets rate limits, timeouts, errors from the model provider and steps that fail. A claim that hits a rate limit or a timeout waits and carries on from where it got to, as the same attempt, and one still hitting them after its waits stays in progress for the next dispatch. A claim that fails with any other error before it is decided goes back in the queue and the same dispatch tries it once more, and a claim that fails twice is left for a handler. One bad claim never stops the dispatch. No claim is decided or paid twice: if a step is repeated, a decision or payment already recorded counts as done.

We record the tokens and the cost of every model call, as the model provider reports them, and the time the agent spends working on each claim, which leaves out any wait for a handler's sign-off. Each claim has a session of its own in Langfuse, and every claim's trace is tagged with its dispatch or evaluation, so a whole run can be found together.


## The claim agent's configuration

The claim agent's instructions, model and reasoning effort make up one configuration, kept in versions. Version 1 is the claim agent as it was when versions began, on GPT-6 Luna at low reasoning effort. Each version records what changed, the reason, who proposed it, who approved it and when. A dispatch and an evaluation record the version they used, and use the current one.

## The judge

Every claim of an evaluation is graded against the handler's reason and reference: a grade from F to A with a score from 0 to 3, and whether the agent gave the same grounds and the same section. A claim the agent didn't decide gets an F, and a claim the judge couldn't grade shows as not graded and is left out of the average. The judge's cost is recorded with the evaluation, apart from the claim agent's cost.

## The improver

A handler who can sign off over the limit starts a round, and can stop it. Only one round is open at a time, and a round works to the improvement settings as they stood when it started.

- A version's scores are the averages of the whole-set evaluations that rounds ran on it. If the current version doesn't yet have one on the evaluation set and two on the held-out set, the round runs them first.
- A second agent, the improver, then follows its recipe: it reads the current version's scores, its wrong claims and weakest explanations on the evaluation set with our handlers' decisions and reasons, the earlier rounds and our rules, and from the held-out set the scores only. It proposes a new version with its reason, which waits for a handler to approve or reject it. A rejection carries the handler's reason back to it.
- An approved version is evaluated once on the evaluation set and twice on the held-out set. It is kept, and becomes current, when its held-out average meets the business objectives, at least one measure improves by more than its noise and none gets worse by more than its tolerance. Otherwise it is rolled back, as is a version with no grade, one whose evaluations were stopped and one the round can't afford to evaluate.
- The improver then proposes a new recipe, which a handler approves or rejects in the same way.
- A round has a spending limit covering the improver's calls, its evaluations and the judge. An evaluation likely to cost more than is left is refused, and once the limit is spent no new claim starts. A round stopped before its verdict leaves the current version as it was.
- The improver can't change the business objectives, the noise and tolerance, the spending limit, the models allowed, the approval limit, the evaluation sets or the judge. Nothing it proposes takes effect until a handler approves it.

## Settings

Every handler sees the settings, and a handler who can sign off over the limit changes them: the approval limit ($1,000 to start with), the floors on held-out accuracy and the judge's grade, the noise and tolerance for accuracy, the grade, cost and time per claim, the spending limit of a round and the claim agents at once in its evaluations. Each change records who made it and when. A new approval limit applies to the decisions recorded after it. The models the claim agent may use, with their efforts and prices, are set in a file and not on the page. Each browser remembers the appearance: light, dark or the same as the computer.

Only one dispatch, evaluation or stretch of the improver's work runs at a time, and a start or a decision refused for that says what is running. While a round waits for a handler, dispatches and evaluations can run.

## Who may call the backend

The agent's calls to the backend carry a key, a random value of at least 32 characters kept as `UNDERCOVER_API_KEY`. A request that only the agent's side makes, such as recording a decision, a payment, a step, a model call or a work time, or anything the agent's service records about a run or a round, is refused without the right key. A read that both the dashboard and the agent use takes either the key or a signed-in handler. Everything else the dashboard calls needs a signed-in handler, and the key never stands in for one: a sign-off, a dispatch, an evaluation, a round, a decision on a proposal and a change to a setting are refused with only the key, and the agent's service then records a round or a decision for the handler who asked, with the key. The health check is open. With no key set the backend still starts and serves handlers, and refuses everything that needs the key. The agent's service won't start without it.

## What the team needs to see

Every page needs a signed-in handler, shows who is signed in and offers a way to sign out. When a handler may not do something, the page says what and why. The dashboard looks and works like the team's other business software, in light and dark mode on a laptop screen, with a confirmation before any change to the agent or a setting.

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off, decided or left for a handler.
- The current dispatch: each of its claims and where it stands, and its model cost and time. Once it finishes, a summary built from our records, with no model writing it: how many claims were approved, declined and referred, each payout waiting for a sign-off, and each claim left for a handler or still in progress. If the agent isn't running, starting a dispatch says so.
- Each claim in full, with the agent's decision as its whole record (the calculation behind a payout, the section, the reason, who made it and when, and the manual's version), every step the agent took as it happens (what it looked up and where it came from, what it remembered, and anything that was refused, and by whom), and the context it used. For a payout waiting for sign-off, a way for a handler to sign it off, and once it is paid, who signed off and when.
- What the agent is doing on a claim while it works, step by step.
- A scoreboard. A handler starts an evaluation with a chosen number of claim agents at once on one of two labelled sets, whole or just its five `tiny` claims: the evaluation set, which is the 25 claims of the queue, or the held-out set. An evaluation works its own copies of the claims in the same way as a dispatch. The copies never show in the queue, a dispatch never carries them on and nobody can sign them off: an approval held for sign-off counts as finished, and its saved progress is cleared. An evaluation that stopped partway shows as stopped.
- The scoreboard lists the evaluations, newest first, with their set, number of claim agents, version, model, reasoning effort and measures, the judge's average grade among them: decision accuracy (the agent's decision matches the handler's), accuracy (the decision matches and the payout is within a dollar), the cost of mistakes (a wrongful decline costs $1,500, a wrongful approval its payout whether or not it was paid, a needless referral $50, and a wrong amount on a right approval the difference), the straight-through rate (the share of claims not referred), model cost per claim, time per claim and the time for the whole run. A claim the agent didn't decide counts as a referral. Each evaluation opens to its claims, with the handler's decision and payout beside the agent's, its reason, grade, cost and time, the misses easy to spot and each claim linked to its page.
- The Improvement page: where the open round has got to as it happens, a waiting proposal with its diff, model, effort and reason, the verdict, every round with what it tried, its scores before and after, who approved or rejected what and when and what it cost, a chart of each tried version's held-out accuracy and grade, and the recipe's versions.
- The Configuration page: the current version, every version with its held-out scores, and what any version changed from the one before.
- The Settings page.

## Rules

- A payout over the approval limit needs a handler's sign-off. The agent can approve such a claim, but the payment waits until a handler signs off. The system must block the payment until then, even if the agent tries to pay: a payment through the agent's own payment operation is refused for any amount over the approval limit, whatever the claim, and only a sign-off pays a payout over it. The claim agent's six operations are also published as an OpenAPI document of their own, for a Gateway to turn into tools.
- Decisions follow the policy wording and the claims manual. The wording comes first, and the manual covers what the wording leaves open.
- The claim agent keeps its own notes on each customer, when memory is on: after it decides a claim, what the claim said in short (its summary, the benefit, the date and place and the items, never the story or the documents) and what it decided and why. While it works a later claim it can search those notes, for that claim's customer only (claims manual section 11), and never in an evaluation, which leaves no notes either. A claim the security check referred leaves none. Memory off is the default, and a memory that can't be reached never changes a decision.
- Every decision record holds what claims manual section 14 asks for: the decision, the payout, the calculation behind an approval's payout, the section relied on, a reason in plain language, who or what made the decision (the claim agent with its version, or the security check) and when, and the manual's version. The system refuses a record that lacks any of these, naming section 14, and an approval whose payout is not the one the payout rules worked out for the claim on this attempt. The agent is told why and puts it right, up to two more times before the claim fails like any other error.
- Our handlers' own decisions on these claims are in `data/evals/`. We use them to check the agent's work. The claim agent must never see them. The improver reads those on the evaluation set, with their reasons, and nothing in the agent reads the held-out set's. The dashboard shows both sets' decisions.
- Amounts are in US dollars.

## Our records

Everything is in `data/`, described in `data/README.md`: the claims queue, the policies, the customers, the plans, the handlers, the policy wording and the claims manual. UnderCover's context layer serves the data governance team's seven files in `context/` (the data dictionary, the glossary, the plans, the claim rules, the reference data, the policy wording and the claims manual); the app takes its payout rules and the two documents from them when it is seeded. The held-out claims in `data/evals/` are for checking the agent later and stay out of the queue.

## Not for now

- No sign-up.
- No real payments.
- No messages to customers.
- Rejecting a held payout. A handler can only sign off for now.
