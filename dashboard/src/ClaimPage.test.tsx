import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { Handler } from "./api";
import { authAnswer, DANA, emailOf, MARCUS, PASSWORD } from "./auth-stand-in";
import { ClaimPage } from "./ClaimPage";
import { MeContext } from "./me";
import { signIn } from "./session";

const claim = {
  claim_id: "CLM-1001",
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  claim_type: "trip_delay",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Flight home canceled by the airline",
  story: "My flight home from Rome was canceled.",
  items: [
    {
      description: "Airport hotel",
      category: "accommodation",
      amount: "245.00",
    },
    { description: "Dinner", category: "meals", amount: "95.50" },
  ],
  amount_claimed: "340.50",
  documents: [
    { name: "Hotel receipt", type: "receipt", content: "One night, $245.00." },
  ],
  status: "waiting",
  decision: null,
  sign_off: null,
  payment: null,
};

const policy = {
  policy_id: "POL-2001",
  plan: "premium",
  add_ons: ["electronics_plus"],
  purchased_on: "2026-04-22",
  trip: {
    destination: "Rome, Italy",
    departs_on: "2026-06-10",
    returns_on: "2026-06-18",
    trip_cost: "3100.00",
  },
  travelers: ["Maya Patel"],
};

const customer = {
  customer_id: "CUS-3001",
  name: "Maya Patel",
  customer_since: "2023-04-11",
  previous_claims: [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      claim_type: "baggage_delay",
      summary: "Checked bag arrived late",
      outcome: "approved",
      amount_paid: "140.00",
    },
  ],
};

const decision = {
  decision: "approve",
  payout: "340.50",
  explanation: "The delay was long enough.",
  policy_section: "3. Trip Delay",
  decided_by: "UnderCover Agent, version 1",
  decided_at: "2026-11-20T13:58:00Z",
  manual_version: "2026.2",
  calculation: {
    lines: [{ step: "Airport hotel, one night", amount: "340.50" }],
    payout: "340.50",
  },
};

const signOff = {
  handler_id: "HND-01",
  signed_off_by: "Dana Whitfield",
  signed_off_at: "2026-11-20T14:03:00Z",
};

/** A step as the API sends it. */
function step(kind: string, text: string, extra: object = {}) {
  return { kind, text, source: null, refused_by: null, ...extra };
}

function backend(
  overrides: object,
  steps: object[] = [],
  earlier = true,
  evaluation: object | null = null,
) {
  return vi.fn((url: string) => {
    let body: unknown = { ...claim, ...overrides };
    if (url.endsWith("/evaluation")) body = evaluation;
    else if (url.endsWith("/steps")) body = steps;
    else if (url.startsWith("/api/policies/")) body = policy;
    else if (url.startsWith("/api/customers/"))
      body = earlier ? customer : { ...customer, previous_claims: [] };
    return Promise.resolve(Response.json(body));
  });
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

async function show(fetchMock: ReturnType<typeof vi.fn>, me: Handler = DANA) {
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MeContext value={me}>
      <ClaimPage claimId="CLM-1001" />
    </MeContext>,
  );
  await act(() => vi.advanceTimersByTimeAsync(0));
}

it("shows a waiting claim in full", async () => {
  await show(backend({}));
  expect(screen.getByText("CLM-1001")).toBeDefined();
  expect(screen.getByText("Waiting")).toBeDefined();
  expect(
    screen.getByText("My flight home from Rome was canceled."),
  ).toBeDefined();
  expect(screen.getByText("Airport hotel")).toBeDefined();
  expect(screen.getByText("$95.50")).toBeDefined();
  expect(screen.getByText("Total claimed")).toBeDefined();
  expect(screen.getByText("$340.50")).toBeDefined();
  expect(screen.getByText("Hotel receipt")).toBeDefined();
  expect(screen.getByText("One night, $245.00.")).toBeDefined();
  expect(screen.getByText("Electronics plus")).toBeDefined();
  expect(screen.getByText("$3,100.00")).toBeDefined();
  expect(
    screen.getByText(/Checked bag arrived late, approved, paid \$140.00/),
  ).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
  expect(screen.getByText("Nothing yet.")).toBeDefined();
  expect(screen.getByText("Nothing looked up yet.")).toBeDefined();
});

it("shows the steps of a claim in progress and keeps watching it", async () => {
  const fetchMock = backend({ status: "in_progress" }, [
    step("tool_call", 'get_claim {"claim_id": "CLM-1001"}'),
    step("tool_result", "A trip delay claim"),
  ]);
  await show(fetchMock);
  expect(screen.getByText("In progress")).toBeDefined();
  expect(screen.getByText("The agent is working on this claim.")).toBeDefined();
  expect(screen.getByText('get_claim {"claim_id": "CLM-1001"}')).toBeDefined();
  expect(screen.getByText("Tool call")).toBeDefined();
  expect(screen.getByText("Tool result")).toBeDefined();
  const calls = fetchMock.mock.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(1999));
  expect(fetchMock.mock.calls).toHaveLength(calls);
  await act(() => vi.advanceTimersByTimeAsync(1));
  expect(fetchMock.mock.calls.length).toBeGreaterThan(calls);
});

it("shows a decided and paid claim, and stops watching it", async () => {
  const fetchMock = backend(
    {
      status: "decided",
      decision,
      payment: { amount: "340.50", signed_off_by: null, signed_off_at: null },
    },
    [step("reply", "Approved.")],
    false,
  );
  await show(fetchMock);
  expect(screen.getByText("Approved")).toBeDefined();
  expect(screen.getByText("The delay was long enough.")).toBeDefined();
  expect(screen.getByText("Policy section: 3. Trip Delay")).toBeDefined();
  expect(screen.getByText("Paid $340.50.")).toBeDefined();
  expect(screen.getByText("Reply")).toBeDefined();
  expect(screen.getByText("None.")).toBeDefined();
  const calls = fetchMock.mock.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(10000));
  expect(fetchMock.mock.calls).toHaveLength(calls);
});

it("keeps watching an approved claim until it is paid", async () => {
  let paid = false;
  const working = backend({ status: "in_progress", decision }, [
    { kind: "reply", text: "Approved." },
  ]);
  const finished = backend({
    status: "decided",
    decision,
    payment: { amount: "340.50", signed_off_by: null, signed_off_at: null },
  });
  const fetchMock = vi.fn((url: string) => (paid ? finished : working)(url));
  await show(fetchMock);
  expect(screen.getByText("Not paid yet.")).toBeDefined();
  paid = true;
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(screen.getByText("Paid $340.50.")).toBeDefined();
  const calls = fetchMock.mock.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(10000));
  expect(fetchMock.mock.calls).toHaveLength(calls);
});

it("shows a held copy with no sign-off form and a link back", async () => {
  const held = {
    status: "awaiting_sign_off",
    decision: { ...decision, payout: "1500.00" },
  };
  const fetchMock = backend(held, [], true, {
    run_id: "evaluation-1a2b3c4d",
  });
  await show(fetchMock);
  expect(
    screen.getByText(
      "Held for a sign-off. A copy is never signed off or paid.",
    ),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
  expect(screen.queryByText(/Payment blocked/)).toBeNull();
  expect(
    screen
      .getByRole("link", { name: "Back to the evaluation" })
      .getAttribute("href"),
  ).toBe("#/evaluations/evaluation-1a2b3c4d");
  expect(screen.queryByRole("link", { name: "Back to the queue" })).toBeNull();
  const calls = fetchMock.mock.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(10000));
  expect(fetchMock.mock.calls).toHaveLength(calls);
});

it("shows a payment blocked until a handler signs off", async () => {
  await show(
    backend({
      status: "awaiting_sign_off",
      decision: { ...decision, payout: "1500.00" },
    }),
  );
  expect(screen.getByText("Waiting for sign-off")).toBeDefined();
  expect(screen.getByText("$1,500.00")).toBeDefined();
  expect(
    screen.getByText("Payment blocked: waiting for a handler's sign-off."),
  ).toBeDefined();
});

it("shows an approved claim that is not paid yet", async () => {
  await show(backend({ status: "in_progress", decision }));
  expect(screen.getByText("Not paid yet.")).toBeDefined();
  expect(screen.queryByText(/Signed off by/)).toBeNull();
});

it("shows the payment and who signed it off", async () => {
  const payment = {
    amount: "340.50",
    signed_off_by: "Dana Whitfield",
    signed_off_at: "2026-11-20T14:03:00Z",
  };
  await show(
    backend({ status: "decided", decision, sign_off: signOff, payment }),
  );
  expect(screen.getByText("Paid $340.50.")).toBeDefined();
  expect(
    screen.getByText(/Signed off by Dana Whitfield on Nov 20, 2026/),
  ).toBeDefined();
});

it("lets the signed-in handler sign off a payment that is blocked", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) =>
      Promise.resolve(authAnswer(url, init)),
    ),
  );
  await signIn(emailOf(DANA), PASSWORD);
  let signedOff = false;
  const waiting = backend({
    status: "awaiting_sign_off",
    decision: { ...decision, payout: "1500.00" },
  });
  const signed = backend({
    status: "decided",
    decision: { ...decision, payout: "1500.00" },
    sign_off: signOff,
    payment: {
      amount: "1500.00",
      signed_off_by: "Dana Whitfield",
      signed_off_at: "2026-11-20T14:03:00Z",
    },
  });
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === "POST") {
      signedOff = true;
      return Promise.resolve(Response.json({}));
    }
    return (signedOff ? signed : waiting)(url);
  });
  await show(fetchMock);
  expect(screen.getByText("Recorded as Dana Whitfield")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Sign off" }));
  await act(() => vi.advanceTimersByTimeAsync(0));
  const posts = fetchMock.mock.calls.filter(
    ([, init]) => init?.method === "POST",
  );
  expect(posts).toHaveLength(1);
  expect(posts[0]?.[0]).toBe("/api/claims/CLM-1001/sign-off");
  expect(posts[0]?.[1]?.body).toBeUndefined();
  expect(posts[0]?.[1]?.headers).toEqual({
    Authorization: `Bearer token-of-${emailOf(DANA)}`,
  });
  expect(screen.getByText("Decided")).toBeDefined();
  expect(screen.getByText("Paid $1,500.00.")).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
  expect(screen.getByText(/Signed off by Dana Whitfield/)).toBeDefined();
});

it("tells a handler who may not sign off why they can't", async () => {
  await show(
    backend({
      status: "awaiting_sign_off",
      decision: { ...decision, payout: "1500.00" },
    }),
    MARCUS,
  );
  expect(
    screen.getByText(
      "You can't sign off this payout: that takes a handler who can sign off payouts over the limit. Ask one of them.",
    ),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
});

it("gives the backend's reason when a sign-off is refused", async () => {
  const waiting = backend({
    status: "awaiting_sign_off",
    decision: { ...decision, payout: "1500.00" },
  });
  const refusal = { detail: "Claim CLM-1001 is decided" };
  const fetchMock = vi.fn((url: string, init?: RequestInit) =>
    init?.method === "POST"
      ? Promise.resolve(Response.json(refusal, { status: 409 }))
      : waiting(url),
  );
  await show(fetchMock);
  fireEvent.click(screen.getByRole("button", { name: "Sign off" }));
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(screen.getByText("Claim CLM-1001 is decided")).toBeDefined();
});

it("shows a declined claim with no payment", async () => {
  await show(
    backend({
      status: "decided",
      decision: { ...decision, decision: "decline", payout: "0.00" },
    }),
  );
  expect(screen.getByText("Declined")).toBeDefined();
  expect(screen.queryByText(/Paid|Not paid|blocked/)).toBeNull();
});

it("says so when the claim cannot be loaded", async () => {
  await show(vi.fn(() => Promise.resolve(new Response("", { status: 404 }))));
  expect(screen.getByText("The claim could not be loaded.")).toBeDefined();
});

it("shows what the agent looked up in each file, each once, with its source", async () => {
  const glossary = {
    file: "glossary.yaml",
    system: "The policy wording, version 2026.1",
    owner: "Legal",
    reviewed: "2026-09-01",
  };
  const manual = {
    file: "claims_manual.md",
    system: "Claims operations",
    owner: "Head of claims operations",
    reviewed: "2026-09-01",
  };
  await show(
    backend({}, [
      step("lookup", "the term Deductible", { source: glossary }),
      step("lookup", "the term Deductible", { source: glossary }),
      step("lookup", "section 9 of the claims_manual", { source: manual }),
      step("lookup", "the documents for zzzz"),
    ]),
  );
  const used = within(screen.getByRole("region", { name: "Context used" }));
  expect(used.getAllByText("the term Deductible")).toHaveLength(1);
  expect(used.getByText("glossary.yaml")).toBeDefined();
  expect(
    used.getByText(/Head of claims operations, reviewed Sep 1, 2026/),
  ).toBeDefined();
  expect(screen.queryByText("What the agent read")).toBeNull();
});

it("shows a failed attempt and stops watching a claim left for a handler", async () => {
  const fetchMock = backend({ status: "needs_handler" }, [
    { kind: "error", text: "Attempt 1 failed: timed out" },
    { kind: "error", text: "Attempt 2 failed: timed out" },
  ]);
  await show(fetchMock);
  expect(screen.getByText("Left for a handler")).toBeDefined();
  expect(screen.getAllByText("Error")).toHaveLength(2);
  expect(screen.getByText("Attempt 2 failed: timed out")).toBeDefined();
  const calls = fetchMock.mock.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(10000));
  expect(fetchMock.mock.calls).toHaveLength(calls);
});

it("labels each kind of step", async () => {
  const source = {
    file: "plans.yaml",
    system: "Policy administration",
    owner: "Plans team",
    reviewed: "2026-03-01",
  };
  await show(
    backend({ status: "in_progress" }, [
      step("lookup", "Looked up the premium plan", { source }),
      step("memory_search", "Found nothing"),
      step("memory_save", "Saved the claim"),
      step("refusal", "Tool Execution Denied", { refused_by: "gateway" }),
      step("error", "Attempt 1 failed"),
    ]),
  );
  for (const label of [
    "Lookup",
    "Memory search",
    "Memory save",
    "Refused",
    "Error",
  ])
    expect(screen.getByText(label)).toBeDefined();
});
