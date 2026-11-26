# The claims pilot

From the head of claims operations at UnderCover Travel Insurance.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and our policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The pilot

We want an AI agent, the UnderCover Agent, to work the queue the way a handler does. For each claim it should:

- read the claim, the customer's policy and claim history, and the sections of the policy wording and the claims manual it needs
- approve, decline or refer the claim
- work out the payout when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy
Our goal is to handle claims straight through, as accurately as our handlers do.

A handler starts a dispatch from the dashboard's queue page, choosing how many claim agents work at once, from 1 to 25, with 3 to start with. A dispatch works every claim left in progress and every waiting claim, oldest submitted first. Code chooses the claims and keeps track of the run, with no model. Only one dispatch or evaluation runs at a time, and a second start is refused while one is running. One named claim can also be worked from the command line. A claim shows as in progress while the agent works on it. The agent uses GPT-6 Luna with low reasoning effort unless another model is chosen.

When the agent approves a payout over $1,000, it stops and waits for a handler, keeping everything it has worked out. A handler signs off on the claim's page, and the agent picks the claim up from where it stopped and pays it. Between the sign-off and the payment the claim shows as in progress. If the agent isn't running when a handler signs off, the next dispatch picks the claim up. The payment records who signed off and when. A handler can only sign off for now.

If the agent is stopped partway through a claim, by a crash, a restart or Ctrl-C, the next dispatch carries on with that claim from where it got to, and that doesn't count as a new attempt. A dispatch that was stopped shows as stopped, and the next one finishes what it left.

A long run meets rate limits, timeouts, errors from the model provider and steps that fail. A claim that hits a rate limit or a timeout waits and carries on from where it got to, as the same attempt, and one still hitting them after its waits stays in progress for the next dispatch. A claim that fails with any other error before it is decided goes back in the queue and the same dispatch tries it once more, and a claim that fails twice is left for a handler. One bad claim never stops the dispatch. No claim is decided or paid twice: if a step is repeated, a decision or payment already recorded counts as done.

We record the tokens and the cost of every model call, as the model provider reports them, and the time the agent spends working on each claim, which leaves out any wait for a handler's sign-off. Each claim has a session of its own in Langfuse, and every claim's trace is tagged with its dispatch or evaluation, so a whole run can be found together.


## What the team needs to see

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off, decided or left for a handler.
- The current dispatch: each of its claims and where it stands, and its model cost and time. Once it finishes, a summary built from our records, with no model writing it: how many claims were approved, declined and referred, each payout waiting for a sign-off, and each claim left for a handler or still in progress. If the agent isn't running, starting a dispatch says so.
- Each claim in full, with the agent's decision and its reasons, and the sections of the wording and the manual the agent read. For a payout waiting for sign-off, a way for a handler to sign it off, and once it is paid, who signed off and when.
- What the agent is doing on a claim while it works, step by step.
- A scoreboard. A handler starts an evaluation with a chosen number of claim agents at once on one of two labelled sets, whole or just its five `tiny` claims: the evaluation set, which is the 25 claims of the queue, or the held-out set. An evaluation works its own copies of the claims in the same way as a dispatch. The copies never show in the queue, a dispatch never carries them on and nobody can sign them off: an approval held for sign-off counts as finished, and its saved progress is cleared. An evaluation that stopped partway shows as stopped.
- The scoreboard lists the evaluations, newest first, with their set, number of claim agents, model, reasoning effort and measures: decision accuracy (the agent's decision matches the handler's), accuracy (the decision matches and the payout is within a dollar), the cost of mistakes (a wrongful decline costs $1,500, a wrongful approval its payout whether or not it was paid, a needless referral $50, and a wrong amount on a right approval the difference), the straight-through rate (the share of claims not referred), model cost per claim, time per claim and the time for the whole run. A claim the agent didn't decide counts as a referral. Each evaluation opens to its claims, with the handler's decision and payout beside the agent's, its reason, cost and time, the misses easy to spot and each claim linked to its page.
- The claim agent's instructions, read only.

## Rules

- A payout over $1,000 needs a handler's sign-off. The agent can approve such a claim, but the payment waits until a handler signs off. The system must block the payment until then, even if the agent tries to pay.
- Decisions follow the policy wording and the claims manual. The wording comes first, and the manual covers what the wording leaves open.
- Our handlers' own decisions on these claims are in `data/evals/`. We use them to check the agent's work. The agent must never see them.
- Amounts are in US dollars.

## Our records

Everything is in `data/`, described in `data/README.md`: the claims queue, the policies, the customers, the plans, the handlers, the policy wording and the claims manual. The held-out claims in `data/evals/` are for checking the agent later and stay out of the queue.

## Not for now

- No sign-in. Everyone who uses the screens sees everything.
- No real payments.
- No messages to customers.
- Rejecting a held payout. A handler can only sign off for now.
