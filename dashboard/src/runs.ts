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

function payoutOf(payout: string | null): number | null {
  return payout === null ? null : toCents(payout);
}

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
      payout: payoutOf(claim.payout),
    })),
    summary: dispatch.summary && summaryOf(dispatch.summary),
  };
}

/** The labelled sets an evaluation can work. */
export const SET_NAMES = ["evaluation", "held_out"] as const;
export type SetName = (typeof SET_NAMES)[number];

/** Start an evaluation of a set with this many claim agents at once. */
export async function startEvaluation(
  setName: SetName,
  tiny: boolean,
  agents: number,
): Promise<void> {
  await post("/api/evaluations", { set_name: setName, tiny, agents });
}

/** How an evaluation did. Each share is the backend's text, from "0" to "1". */
export interface Measures {
  decision_accuracy: string;
  accuracy: string;
  cost_of_mistakes: number;
  straight_through: string;
  cost_per_claim: string;
  milliseconds_per_claim: number;
  run_milliseconds: number | null;
  /** The judge's average grade, from "0.00" to "3.00", or null with none. */
  grade: string | null;
}

/** The judge's grade of the agent's explanation on a claim. */
export interface ClaimGrade {
  letter: "F" | "C" | "B" | "A";
  grade: string;
  same_grounds: boolean;
  same_section: boolean;
}

export interface Evaluation {
  run_id: string;
  status: RunStatus;
  agents: number;
  model: string;
  effort: string;
  /** The version of the configuration its claim agents worked with. */
  version: number;
  started_at: string;
  set_name: SetName;
  tiny: boolean;
  claim_count: number;
  measures: Measures | null;
  /** The judge's cost in dollars, apart from the claim agent's. */
  judge_cost: string;
}

/** A copy's answer beside the handlers' decision on the claim it came from. */
export interface EvaluationClaim extends RunClaim {
  original_id: string;
  explanation: string | null;
  handler_decision: Verdict;
  handler_payout: number;
  /** True when the answer is not right, and null while there is none. */
  miss: boolean | null;
  /** Null until the evaluation ends, or when the judge gave no grade. */
  grade: ClaimGrade | null;
}

export interface EvaluationDetail extends Evaluation {
  claims: EvaluationClaim[];
}

type MeasuresWire = Omit<Measures, "cost_of_mistakes"> & {
  cost_of_mistakes: string;
};

type EvaluationWire = Omit<Evaluation, "measures"> & {
  measures: MeasuresWire | null;
};

type EvaluationClaimWire = Omit<
  EvaluationClaim,
  "payout" | "handler_payout"
> & { payout: string | null; handler_payout: string };

type EvaluationDetailWire = EvaluationWire & {
  claims: EvaluationClaimWire[];
};

function evaluationOf(evaluation: EvaluationWire): Evaluation {
  const { measures } = evaluation;
  return {
    ...evaluation,
    measures: measures && {
      ...measures,
      cost_of_mistakes: toCents(measures.cost_of_mistakes),
    },
  };
}

/** Every evaluation, newest first. */
export async function fetchEvaluations(): Promise<Evaluation[]> {
  const evaluations = await get<EvaluationWire[]>("/api/evaluations");
  return evaluations.map(evaluationOf);
}

export async function fetchEvaluation(
  runId: string,
): Promise<EvaluationDetail> {
  const path = `/api/evaluations/${encodeURIComponent(runId)}`;
  const detail = await get<EvaluationDetailWire>(path);
  return {
    ...evaluationOf(detail),
    claims: detail.claims.map((claim) => ({
      ...claim,
      payout: payoutOf(claim.payout),
      handler_payout: toCents(claim.handler_payout),
    })),
  };
}

/** The evaluation a claim is a copy for, or null for a claim of the queue. */
export async function fetchClaimEvaluation(
  claimId: string,
): Promise<string | null> {
  const path = `/api/claims/${claimId}/evaluation`;
  const found = await get<{ run_id: string } | null>(path);
  return found?.run_id ?? null;
}
