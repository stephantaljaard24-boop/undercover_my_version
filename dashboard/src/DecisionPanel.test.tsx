import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { ClaimDetail, Decision, Handler, Step } from "./api";
import { DANA } from "./auth-stand-in";
import { DecisionPanel } from "./DecisionPanel";
import { formatDateTime } from "./labels";
import { MeContext } from "./me";

afterEach(cleanup);

const DECIDED_AT = "2026-11-20T13:58:00Z";

const decision: Decision = {
  decision: "approve",
  payout: 42_000,
  explanation: "The delay was long enough.",
  policy_section: "3. Trip Delay",
  decided_by: "UnderCover Agent, version 2",
  decided_at: DECIDED_AT,
  manual_version: "2026.2",
  calculation: {
    lines: [
      { step: "Airport hotel, one night", amount: 24_500 },
      { step: "Dinner and breakfast", amount: 9_500 },
      { step: "Taxis", amount: 8_000 },
    ],
    payout: 42_000,
  },
};

function claim(overrides: Partial<ClaimDetail> = {}): ClaimDetail {
  return {
    claim_id: "CLM-1001",
    policy_id: "POL-2001",
    customer_id: "CUS-3001",
    claim_type: "trip_delay",
    submitted_on: "2026-06-24",
    incident_date: "2026-06-18",
    incident_location: "Rome, Italy",
    summary: "Flight home canceled",
    story: "",
    items: [],
    amount_claimed: 42_000,
    documents: [],
    status: "decided",
    decision,
    sign_off: null,
    payment: { amount: 42_000, signed_off_by: null, signed_off_at: null },
    ...overrides,
  };
}

function show(
  detail: ClaimDetail,
  steps: Step[] = [],
  copy = false,
  me: Handler = DANA,
) {
  render(
    <MeContext value={me}>
      <DecisionPanel
        claim={detail}
        steps={steps}
        copy={copy}
        onSignedOff={vi.fn()}
      />
    </MeContext>,
  );
}

it("shows the whole record of an approval: the calculation, who, when and the manual", () => {
  show(claim());
  expect(screen.getByText("Approved")).toBeDefined();
  expect(screen.getByText("The delay was long enough.")).toBeDefined();
  expect(screen.getByText("How the payout was worked out")).toBeDefined();
  expect(screen.getByText("Airport hotel, one night")).toBeDefined();
  expect(screen.getByText("$245.00")).toBeDefined();
  expect(screen.getByText("Payout")).toBeDefined();
  expect(screen.getByText("3. Trip Delay")).toBeDefined();
  expect(screen.getByText("UnderCover Agent, version 2")).toBeDefined();
  expect(screen.getByText(formatDateTime(DECIDED_AT))).toBeDefined();
  expect(screen.getByText("Version 2026.2")).toBeDefined();
  expect(screen.getByText("Paid $420.00.")).toBeDefined();
});

it("shows a decline with who made it and no calculation", () => {
  show(
    claim({
      decision: {
        ...decision,
        decision: "decline",
        payout: 0,
        calculation: null,
      },
      payment: null,
    }),
  );
  expect(screen.getByText("Declined")).toBeDefined();
  expect(screen.queryByText("How the payout was worked out")).toBeNull();
  expect(screen.getByText("UnderCover Agent, version 2")).toBeDefined();
  expect(screen.queryByText(/Paid/)).toBeNull();
});

it("shows a referral made by the security check", () => {
  show(
    claim({
      decision: {
        ...decision,
        decision: "refer",
        payout: 0,
        calculation: null,
        decided_by: "Security check",
        policy_section: "Security check",
      },
      payment: null,
    }),
  );
  expect(screen.getByText("Referred")).toBeDefined();
  expect(screen.getAllByText("Security check")).toHaveLength(2);
});

it("says a payment is waiting for a sign-off when the payout is over the limit", () => {
  show(claim({ status: "awaiting_sign_off", payment: null }));
  expect(
    screen.getByText("Payment blocked: waiting for a handler's sign-off."),
  ).toBeDefined();
});

it("says the Gateway refused a payment it held", () => {
  const refusal: Step = {
    id: 1,
    kind: "refusal",
    text: "The Gateway refused this call: over the limit",
    source: null,
    refused_by: "gateway",
  };
  show(claim({ status: "awaiting_sign_off", payment: null }), [refusal]);
  expect(
    screen.getByText(
      "Payment blocked: the Gateway refused it, so it waits for a handler's sign-off.",
    ),
  ).toBeDefined();
});
