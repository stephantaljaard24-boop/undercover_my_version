import type { SectionRead, Status, Verdict } from "./api";
import { formatCents } from "./money";
import type { Stage } from "./rounds";
import type { Evaluation, Measures, RunStatus, SetName } from "./runs";
import { shiftPoint } from "./settingFields";
import type { Part, Scores, Standing } from "./versions";

export const STATUS_LABELS: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  awaiting_sign_off: "Waiting for sign-off",
  decided: "Decided",
  needs_handler: "Left for a handler",
};

/** The brand's colors, which a status is shown in. */
export type Tone = "green" | "marigold" | "coral" | "cerulean" | "raspberry";

export const STATUS_TONES: Record<Status, Tone> = {
  waiting: "green",
  in_progress: "marigold",
  awaiting_sign_off: "coral",
  decided: "cerulean",
  needs_handler: "raspberry",
};

export const RUN_STATUS_TONES: Record<RunStatus, Tone> = {
  running: "marigold",
  finished: "cerulean",
  stopped: "raspberry",
};

export const VERDICT_TONES: Record<Verdict, Tone> = {
  approve: "green",
  refer: "marigold",
  decline: "coral",
};

export const STANDING_LABELS: Record<Standing, string> = {
  current: "Current",
  kept: "Kept",
  rolled_back: "Rolled back",
  under_test: "Under test",
};

export const STANDING_TONES: Record<Standing, Tone> = {
  current: "green",
  kept: "cerulean",
  rolled_back: "raspberry",
  under_test: "marigold",
};

export const PART_LABELS: Record<Part, string> = {
  instructions: "Instructions",
  model: "Model",
  effort: "Reasoning effort",
};

export const STAGE_LABELS: Record<Stage, string> = {
  first_evaluations: "First evaluations",
  improving: "Improver working",
  change_waiting: "Change waiting for approval",
  evaluating: "Evaluations",
  verdict: "Verdict",
  recipe_waiting: "Recipe waiting for approval",
  finished: "Finished",
  stopped: "Stopped",
};

export const STAGE_TONES: Record<Stage, Tone> = {
  first_evaluations: "marigold",
  improving: "marigold",
  change_waiting: "coral",
  evaluating: "marigold",
  verdict: "marigold",
  recipe_waiting: "coral",
  finished: "cerulean",
  stopped: "raspberry",
};

/** A version's scores, in the order they are compared. */
export const SCORE_MEASURES: {
  label: string;
  short: string;
  value: (scores: Scores) => string;
}[] = [
  {
    label: "Accuracy",
    short: "Accuracy",
    value: (s) => formatShare(s.accuracy),
  },
  {
    label: "Judge's grade",
    short: "Grade",
    value: (s) => s.grade ?? "none",
  },
  {
    label: "Cost per claim",
    short: "Cost",
    value: (s) => formatCost(s.cost_per_claim),
  },
  {
    label: "Time per claim",
    short: "Time",
    value: (s) => formatDuration(Number(shiftPoint(s.seconds_per_claim, 3))),
  },
];

export const RUN_STATUS_LABELS: Record<RunStatus, string> = {
  running: "Running",
  finished: "Finished",
  stopped: "Stopped",
};

export const DOCUMENT_LABELS: Record<SectionRead["document"], string> = {
  policy_wording: "Policy wording",
  claims_manual: "Claims manual",
};

export const VERDICT_LABELS: Record<Verdict, string> = {
  approve: "Approved",
  decline: "Declined",
  refer: "Referred",
};

export const SET_LABELS: Record<SetName, string> = {
  evaluation: "Evaluation set",
  held_out: "Held-out set",
};

/** Name an evaluation by its set, saying when it is only the tiny claims. */
export function setTitle({
  set_name,
  tiny,
}: Pick<Evaluation, "set_name" | "tiny">): string {
  return tiny ? `${SET_LABELS[set_name]}, tiny` : SET_LABELS[set_name];
}

/** Show a share of claims, such as "0.8400", as 84%. */
export function formatShare(share: string): string {
  return `${String(Math.round(Number(share) * 100))}%`;
}

/** The measures of an evaluation, in the order the scoreboard shows them. */
export const MEASURES: {
  label: string;
  value: (measures: Measures) => string;
}[] = [
  {
    label: "Decision accuracy",
    value: (m) => formatShare(m.decision_accuracy),
  },
  { label: "Accuracy", value: (m) => formatShare(m.accuracy) },
  { label: "Judge's grade, of 3", value: (m) => m.grade ?? "Not graded" },
  { label: "Cost of mistakes", value: (m) => formatCents(m.cost_of_mistakes) },
  { label: "Straight-through", value: (m) => formatShare(m.straight_through) },
  { label: "Cost per claim", value: (m) => formatCost(m.cost_per_claim) },
  {
    label: "Time per claim",
    value: (m) => formatDuration(m.milliseconds_per_claim),
  },
  {
    label: "Run time",
    value: (m) =>
      m.run_milliseconds === null
        ? "Not finished"
        : formatDuration(m.run_milliseconds),
  },
];

/** Show a model cost in dollars, such as "0.000532", as $0.000532. */
export function formatCost(cost: string): string {
  return `$${cost}`;
}

/** Show 4200 milliseconds as "4.2 s" and 125000 as "2 min 5 s". */
export function formatDuration(milliseconds: number): string {
  if (milliseconds < 60_000) return `${(milliseconds / 1000).toFixed(1)} s`;
  const seconds = Math.round(milliseconds / 1000);
  return `${String(Math.floor(seconds / 60))} min ${String(seconds % 60)} s`;
}

/** Show a timestamp's time of day to the second, in the viewer's time. */
export function formatTime(timestamp: string): string {
  return new Date(timestamp).toLocaleTimeString("en-US", {
    timeStyle: "medium",
  });
}

/** Show "trip_delay" as "Trip delay". */
export function formatType(type: string): string {
  const words = type.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Show "2026-06-24" as "Jun 24, 2026". */
export function formatDate(date: string): string {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

/** Show "2026-11-20T14:03:00Z" as "Nov 20, 2026, 2:03 PM" in the viewer's time. */
export function formatDateTime(timestamp: string): string {
  return new Date(timestamp).toLocaleString("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}
