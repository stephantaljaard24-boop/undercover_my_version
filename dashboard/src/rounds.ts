/** Rounds of improvement, and what a handler does about one. */
import { get, post } from "./http";
import { toCents } from "./money";
import type { SetName, RunStatus } from "./runs";
import type { Settings } from "./settings";
import type { DiffLine, Scores } from "./versions";

export type Stage =
  | "first_evaluations"
  | "improving"
  | "change_waiting"
  | "evaluating"
  | "verdict"
  | "recipe_waiting"
  | "finished"
  | "stopped";

/** What a handler decides on: a new version of the configuration, or a recipe. */
export interface Proposal {
  number: number;
  kind: "change" | "recipe";
  reason: string;
  model: string | null;
  effort: string | null;
  model_before: string | null;
  effort_before: string | null;
  /** What it changes from the instructions, or the recipe, it came from. */
  lines: DiffLine[];
  /** Null while it waits. */
  approved: boolean | null;
  decided_by: string | null;
  decided_at: string | null;
  rejection: string | null;
  /** The version of the configuration or the recipe saved from it. */
  saved: number | null;
}

export interface RoundEvaluation {
  run_id: string;
  version: number;
  set_name: SetName;
  status: RunStatus;
}

export type RoundSettings = Pick<
  Settings,
  "floors" | "noise" | "tolerance" | "round_limit" | "agents"
>;

export interface Round {
  round_id: string;
  stage: Stage;
  started_by: string;
  started_at: string;
  finished_at: string | null;
  recipe_version: number;
  base_version: number;
  settings: RoundSettings;
  tried_version: number | null;
  kept: boolean | null;
  why: string | null;
  /** The held-out scores the verdict compared. */
  before: Scores | null;
  after: Scores | null;
  new_recipe: number | null;
  ending: string | null;
  /** The cost in dollars to six places. */
  cost: string;
  /** How many of the three evaluations of the stage under way have started. */
  progress: number;
  evaluations: RoundEvaluation[];
  proposals: Proposal[];
}

type RoundWire = Omit<Round, "settings"> & {
  settings: Omit<RoundSettings, "round_limit"> & { round_limit: string };
};

export function isOpen({ stage }: Round): boolean {
  return stage !== "finished" && stage !== "stopped";
}

export function isWaiting({ stage }: Round): boolean {
  return stage === "change_waiting" || stage === "recipe_waiting";
}

/** The proposal a round waits for a handler to decide, if it waits. */
export function waitingProposal(round: Round): Proposal | null {
  if (!isWaiting(round)) return null;
  return round.proposals.find((one) => one.approved === null) ?? null;
}

/** Every round, newest first. */
export async function fetchRounds(): Promise<Round[]> {
  const rounds = await get<RoundWire[]>("/api/rounds");
  return rounds.map((round) => ({
    ...round,
    settings: {
      ...round.settings,
      round_limit: toCents(round.settings.round_limit),
    },
  }));
}

export async function startRound(): Promise<void> {
  await post("/api/rounds");
}

function roundPath(roundId: string): string {
  return `/api/rounds/${encodeURIComponent(roundId)}`;
}

export async function stopRound(roundId: string): Promise<void> {
  await post(`${roundPath(roundId)}/stop`);
}

export async function approveProposal(
  roundId: string,
  number: number,
): Promise<void> {
  await post(`${roundPath(roundId)}/proposals/${String(number)}/approve`);
}

export async function rejectProposal(
  roundId: string,
  number: number,
  reason: string,
): Promise<void> {
  const path = `${roundPath(roundId)}/proposals/${String(number)}/reject`;
  await post(path, { reason });
}
