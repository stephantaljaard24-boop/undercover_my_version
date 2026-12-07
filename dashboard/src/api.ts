import { get, post } from "./http";
import { toCents } from "./money";

/** Every status a claim can have, in the order the queue shows them. */
export const STATUSES = [
  "waiting",
  "in_progress",
  "awaiting_sign_off",
  "decided",
  "needs_handler",
] as const;
export type Status = (typeof STATUSES)[number];
export type Verdict = "approve" | "decline" | "refer";
export type StepKind =
  | "tool_call"
  | "tool_result"
  | "reply"
  | "error"
  | "lookup"
  | "memory_search"
  | "memory_save"
  | "refusal";

/** The file of the context layer a lookup came from, and where the file came from. */
export interface StepSource {
  file: string;
  system: string;
  owner: string;
  reviewed: string;
}

/** Everything here shows amounts as whole cents. */
export interface ClaimSummary {
  claim_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  submitted_on: string;
  amount_claimed: number;
  status: Status;
  decision: Verdict | null;
  payout: number | null;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface Document {
  name: string;
  type: string;
  content: string;
}

export interface CalculationStep {
  step: string;
  amount: number;
}

/** How a payout was worked out, with each amount in whole cents. */
export interface Calculation {
  lines: CalculationStep[];
  payout: number;
}

export interface Decision {
  decision: Verdict;
  payout: number;
  explanation: string;
  policy_section: string;
  /** Who or what made it, such as "UnderCover Agent, version 1". */
  decided_by: string;
  decided_at: string;
  /** The claims manual's version when it was made. */
  manual_version: string;
  /** None for a decline or a referral. */
  calculation: Calculation | null;
}

export interface SignOff {
  handler_id: string;
  signed_off_by: string;
  signed_off_at: string;
}

export interface Payment {
  amount: number;
  signed_off_by: string | null;
  signed_off_at: string | null;
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  can_approve_over_limit: boolean;
}

export interface ClaimDetail {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: Item[];
  amount_claimed: number;
  documents: Document[];
  status: Status;
  decision: Decision | null;
  sign_off: SignOff | null;
  payment: Payment | null;
}

export interface Policy {
  policy_id: string;
  plan: string;
  add_ons: string[];
  purchased_on: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
}

export interface PreviousClaim {
  claim_id: string;
  filed_on: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface Customer {
  customer_id: string;
  name: string;
  customer_since: string;
  previous_claims: PreviousClaim[];
}

export interface Step {
  /** The step's position, which holds because steps are only ever added. */
  id: number;
  kind: StepKind;
  text: string;
  source: StepSource | null;
  /** Who turned a call down, when it was the Gateway. */
  refused_by: "gateway" | null;
}

export interface ClaimView {
  claim: ClaimDetail;
  policy: Policy;
  customer: Customer;
  steps: Step[];
}

/** The same shape as the API sends it, with each amount a dollar string. */
type Wire<T, K extends keyof T> = Omit<T, K> & Record<K, string>;

type ClaimSummaryWire = Omit<ClaimSummary, "amount_claimed" | "payout"> & {
  amount_claimed: string;
  payout: string | null;
};

type ClaimDetailWire = Omit<
  ClaimDetail,
  "amount_claimed" | "items" | "decision" | "payment"
> & {
  amount_claimed: string;
  items: Wire<Item, "amount">[];
  decision:
    | (Omit<Decision, "payout" | "calculation"> & {
        payout: string;
        calculation: {
          lines: Wire<CalculationStep, "amount">[];
          payout: string;
        } | null;
      })
    | null;
  payment: Wire<Payment, "amount"> | null;
};

type PolicyWire = Omit<Policy, "trip"> & {
  trip: Wire<Policy["trip"], "trip_cost">;
};

type CustomerWire = Omit<Customer, "previous_claims"> & {
  previous_claims: Wire<PreviousClaim, "amount_paid">[];
};

export async function fetchClaims(): Promise<ClaimSummary[]> {
  const claims = await get<ClaimSummaryWire[]>("/api/claims");
  return claims.map((claim) => ({
    ...claim,
    amount_claimed: toCents(claim.amount_claimed),
    payout: claim.payout === null ? null : toCents(claim.payout),
  }));
}

async function fetchClaim(claimId: string): Promise<ClaimDetail> {
  const claim = await get<ClaimDetailWire>(`/api/claims/${claimId}`);
  return {
    ...claim,
    amount_claimed: toCents(claim.amount_claimed),
    items: claim.items.map((item) => ({
      ...item,
      amount: toCents(item.amount),
    })),
    decision: claim.decision && {
      ...claim.decision,
      payout: toCents(claim.decision.payout),
      calculation: claim.decision.calculation && {
        payout: toCents(claim.decision.calculation.payout),
        lines: claim.decision.calculation.lines.map((line) => ({
          ...line,
          amount: toCents(line.amount),
        })),
      },
    },
    payment: claim.payment && {
      ...claim.payment,
      amount: toCents(claim.payment.amount),
    },
  };
}

async function fetchPolicy(policyId: string): Promise<Policy> {
  const policy = await get<PolicyWire>(`/api/policies/${policyId}`);
  return {
    ...policy,
    trip: { ...policy.trip, trip_cost: toCents(policy.trip.trip_cost) },
  };
}

async function fetchCustomer(customerId: string): Promise<Customer> {
  const customer = await get<CustomerWire>(`/api/customers/${customerId}`);
  return {
    ...customer,
    previous_claims: customer.previous_claims.map((claim) => ({
      ...claim,
      amount_paid: toCents(claim.amount_paid),
    })),
  };
}

/** Load a claim with its policy, its customer and the agent's steps. */
export async function fetchClaimView(claimId: string): Promise<ClaimView> {
  const claim = await fetchClaim(claimId);
  const [policy, customer, steps] = await Promise.all([
    fetchPolicy(claim.policy_id),
    fetchCustomer(claim.customer_id),
    get<Omit<Step, "id">[]>(`/api/claims/${claimId}/steps`),
  ]);
  return {
    claim,
    policy,
    customer,
    steps: steps.map((step, id) => ({ ...step, id })),
  };
}

/** The handler who is signed in, and what they may do. */
export async function fetchMe(): Promise<Handler> {
  return get<Handler>("/api/me");
}

/** Sign off the payout on a claim as the signed-in handler. */
export async function signOff(claimId: string): Promise<void> {
  await post(`/api/claims/${claimId}/sign-off`);
}
