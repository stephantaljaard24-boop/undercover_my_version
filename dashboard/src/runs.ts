import type { Status, Verdict } from "./api";
import { get } from "./http";
import { toCents } from "./money";

export type RunStatus = "running" | "finished" | "stopped";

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
