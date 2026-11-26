import type { Status, Verdict } from "./api";
import { get, post } from "./http";
import { toCents } from "./money";

export type RunStatus = "running" | "finished" | "stopped";

/** The most claim agents that may work at once, and how many a form starts with. */
export const MAX_AGENTS = 25;
export const DEFAULT_AGENTS = 3;

/** True for a whole number of claim agents from 1 to the most allowed. */
export function isAgentCount(text: string): boolean {
  const count = Number(text);
  return Number.isInteger(count) && count >= 1 && count <= MAX_AGENTS;
}

/** Start a dispatch of the queue with this many claim agents at once. */
export async function startDispatch(agents: number): Promise<void> {
  await post("/api/dispatches", { agents });
}

/** One claim of a run: where it stands now, and what the run spent on it. */
export interface RunClaim {
  claim_id: string;
  status: Status;
  decision: Verdict | null;
  payout: number | null;
  started_at: string | null;
  /** The model cost in dollars to six places, kept as the backend's text. */
  cost: string;
  milliseconds: number;
}

export interface HeldPayout {
  claim_id: string;
  payout: number;
}

/** How a dispatch's claims stood when it finished. */
export interface Summary {
  approved: number;
  declined: number;
  referred: number;
  awaiting_sign_off: HeldPayout[];
  needs_handler: string[];
  in_progress: string[];
  waiting: string[];
}

export interface Dispatch {
  run_id: string;
  status: RunStatus;
  agents: number;
  model: string;
  effort: string;
  claims: RunClaim[];
  cost: string;
  milliseconds: number;
  run_milliseconds: number | null;
  summary: Summary | null;
}

type RunClaimWire = Omit<RunClaim, "payout"> & { payout: string | null };

type SummaryWire = Omit<Summary, "awaiting_sign_off"> & {
  awaiting_sign_off: { claim_id: string; payout: string }[];
};

type DispatchWire = Omit<Dispatch, "claims" | "summary"> & {
  claims: RunClaimWire[];
  summary: SummaryWire | null;
};

function summaryOf(summary: SummaryWire): Summary {
  return {
    ...summary,
    awaiting_sign_off: summary.awaiting_sign_off.map((held) => ({
      ...held,
      payout: toCents(held.payout),
    })),
  };
}

/** The latest dispatch, or null when there has been none. */
export async function fetchCurrentDispatch(): Promise<Dispatch | null> {
  const dispatch = await get<DispatchWire | null>("/api/dispatches/current");
  if (dispatch === null) return null;
  return {
    ...dispatch,
    claims: dispatch.claims.map((claim) => ({
      ...claim,
      payout: claim.payout === null ? null : toCents(claim.payout),
    })),
    summary: dispatch.summary && summaryOf(dispatch.summary),
  };
}
