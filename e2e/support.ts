import type { Page } from "@playwright/test";
import { AGENT_HEADERS, AGENT_PORT, API, AUTH, PASSWORD } from "./stand-ins";

type StepKind =
  | "tool_call"
  | "tool_result"
  | "reply"
  | "error"
  | "lookup"
  | "memory_search"
  | "memory_save"
  | "refusal";

interface StepSource {
  file: string;
  system: string;
  owner: string;
  reviewed: string;
}

function emailOf(name: string): string {
  return `${name}@undercover.example`;
}

/** Fill in the sign-in page that is showing. */
export async function signInOnThePage(
  page: Page,
  name: string,
  password = PASSWORD,
): Promise<void> {
  await page.getByLabel("Email").fill(emailOf(name));
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** The headers of a handler's request, with a token from the stand-in. */
async function asHandler(name: string): Promise<Record<string, string>> {
  const response = await fetch(`${AUTH}/auth/v1/token?grant_type=password`, {
    method: "POST",
    body: JSON.stringify({ email: emailOf(name), password: PASSWORD }),
  });
  const session = (await response.json()) as { access_token: string };
  return { Authorization: `Bearer ${session.access_token}` };
}

async function send(path: string, body?: object): Promise<Response> {
  const response = await fetch(`${API}${path}`, {
    method: "POST",
    headers: { ...AGENT_HEADERS, "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${path} gave ${String(response.status)}`);
  return response;
}

async function post(path: string, body?: object): Promise<void> {
  await send(path, body);
}

/** How many claims are in each status, from the API. */
export async function countByStatus(): Promise<Record<string, number>> {
  const response = await fetch(`${API}/claims`, { headers: AGENT_HEADERS });
  const claims = (await response.json()) as { status: string }[];
  const counts: Record<string, number> = {};
  for (const { status } of claims) counts[status] = (counts[status] ?? 0) + 1;
  return counts;
}

export async function startClaim(claimId: string): Promise<void> {
  await post(`/claims/${claimId}/start`);
}

export async function addStep(
  claimId: string,
  kind: StepKind,
  text: string,
  extra: { source?: StepSource; refused_by?: "gateway" } = {},
): Promise<void> {
  await post(`/claims/${claimId}/steps`, {
    kind,
    text,
    source: null,
    refused_by: null,
    ...extra,
  });
}

/** Fail a claim that is in progress, as the agent does when something breaks. */
export async function failClaim(
  claimId: string,
  reason: string,
): Promise<void> {
  await post(`/claims/${claimId}/fail`, { reason });
}

/** Record a new dispatch, as the agent does, and return its id. */
export async function createDispatch(agents: number): Promise<string> {
  const response = await fetch(`${API}/runs/dispatches`, {
    method: "POST",
    headers: { ...AGENT_HEADERS, "Content-Type": "application/json" },
    body: JSON.stringify({
      agents,
      version: 1,
      model: "a-made-up-model",
      effort: "low",
    }),
  });
  const { run_id: runId } = (await response.json()) as { run_id: string };
  return runId;
}

/** Record a new evaluation, which makes its own copies of a set's claims. */
export async function createEvaluation(
  setName: "evaluation" | "held_out",
  tiny: boolean,
  agents: number,
  round: { roundId: string | null; version: number } = {
    roundId: null,
    version: 1,
  },
): Promise<{ runId: string; claimIds: string[] }> {
  const response = await fetch(`${API}/runs/evaluations`, {
    method: "POST",
    headers: { ...AGENT_HEADERS, "Content-Type": "application/json" },
    body: JSON.stringify({
      set_name: setName,
      tiny,
      round_id: round.roundId,
      agents,
      version: round.version,
      model: "a-made-up-model",
      effort: "low",
    }),
  });
  const run = (await response.json()) as {
    run_id: string;
    claim_ids: string[];
  };
  return { runId: run.run_id, claimIds: run.claim_ids };
}

export async function setRunClaims(
  runId: string,
  claimIds: string[],
): Promise<void> {
  const response = await fetch(`${API}/runs/${runId}/claims`, {
    method: "PUT",
    headers: { ...AGENT_HEADERS, "Content-Type": "application/json" },
    body: JSON.stringify({ claim_ids: claimIds }),
  });
  if (!response.ok) throw new Error(`claims gave ${String(response.status)}`);
}

export async function finishRun(runId: string): Promise<void> {
  await post(`/runs/${runId}/finish`);
}

/** Record a made-up model call and stretch of work on a claim of a run. */
export async function recordUsage(
  claimId: string,
  runId: string,
  cost: string,
  milliseconds: number,
): Promise<void> {
  await post(`/claims/${claimId}/model-calls`, {
    run_id: runId,
    input_tokens: 1000,
    output_tokens: 50,
    cost,
  });
  await post(`/claims/${claimId}/work-time`, { run_id: runId, milliseconds });
}

/** The payout an expense of this amount under emergency medical gives. */
async function calculated(claimId: string, amount: string): Promise<string> {
  const line = {
    description: "A made-up expense",
    amount,
    kind: "expense",
    quantity: 1,
    nights: 0,
    hours: 0,
  };
  const response = await send(`/claims/${claimId}/payout-calculation`, {
    benefit: "emergency_medical",
    lines: [line],
    paid_by_others: "0.00",
  });
  return ((await response.json()) as { payout: string }).payout;
}

/**
 * Work out a payout of this amount on a started claim, so that an approval of it
 * can be recorded: the expense is the payout plus the plan's deductible, which a
 * first calculation of the payout alone shows.
 */
async function calculate(claimId: string, payout: string): Promise<void> {
  const after = await calculated(claimId, payout);
  const deductible = (Number(payout) * 100 - Number(after) * 100) / 100;
  await calculated(claimId, (Number(payout) + deductible).toFixed(2));
}

/** Record a made-up decision, which is not one of the handlers' answers. */
export async function decide(
  claimId: string,
  decision: "approve" | "decline" | "refer",
  payout: string,
): Promise<void> {
  if (decision === "approve") await calculate(claimId, payout);
  await post(`/claims/${claimId}/decision`, {
    decision,
    payout,
    explanation: "A made-up decision for a test.",
    policy_section: "3. Trip Delay",
    decided_by: "UnderCover Agent, version 1",
  });
}

/** Try to pay a claim and return the status code the backend answered with. */
export async function pay(claimId: string, amount: string): Promise<number> {
  const response = await fetch(`${API}/claims/${claimId}/payment`, {
    method: "POST",
    headers: { ...AGENT_HEADERS, "Content-Type": "application/json" },
    body: JSON.stringify({ amount }),
  });
  return response.status;
}

/** Sign a claim off as a handler, as the dashboard does, and say how it went. */
export async function signOff(
  claimId: string,
  name = "dana.whitfield",
): Promise<number> {
  const response = await fetch(`${API}/claims/${claimId}/sign-off`, {
    method: "POST",
    headers: await asHandler(name),
  });
  return response.status;
}

const AGENT = `http://127.0.0.1:${String(AGENT_PORT)}`;

/** The claims the backend has told the stand-in for the agent about. */
export async function toldToTheAgent(): Promise<string[]> {
  const response = await fetch(`${AGENT}/received`);
  return (await response.json()) as string[];
}

/** What each run was started with, as the stand-in for the agent received it. */
export async function startsReceived(): Promise<unknown[]> {
  const response = await fetch(`${AGENT}/starts`);
  return (await response.json()) as unknown[];
}

/** Record something about a round, as the agent's service does. */
export async function recordInRound(
  roundId: string,
  path: string,
  body?: object,
): Promise<unknown> {
  const response = await fetch(`${API}/runs/rounds/${roundId}/${path}`, {
    method: "POST",
    headers: { ...AGENT_HEADERS, "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${path} gave ${String(response.status)}`);
  return response.json();
}

export async function latestRound(): Promise<{ round_id: string }> {
  const response = await fetch(`${API}/rounds`, {
    headers: await asHandler("dana.whitfield"),
  });
  const latest = ((await response.json()) as { round_id: string }[]).at(0);
  if (!latest) throw new Error("There is no round");
  return latest;
}

/** Run the evaluations the round plans, with one made-up answer on every claim. */
export async function runRoundEvaluations(
  roundId: string,
  purpose: "first" | "version",
  answer: "decline" | "refer",
): Promise<void> {
  const plan = (await recordInRound(roundId, "plan", { purpose })) as {
    configuration: { version: number };
    sets: ("evaluation" | "held_out")[];
  };
  for (const setName of plan.sets) {
    const { runId, claimIds } = await createEvaluation(setName, false, 25, {
      roundId,
      version: plan.configuration.version,
    });
    await Promise.all(
      claimIds.map(async (claimId) => {
        await startClaim(claimId);
        await decide(claimId, answer, "0.00");
      }),
    );
    // 25 claims' use at $0.0001 each, recorded once: hundreds of writes to
    // SQLite one after another take most of a test's time.
    const [first] = claimIds;
    if (first) await recordUsage(first, runId, "0.0025", 25_000);
    await finishRun(runId);
  }
}
