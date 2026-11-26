import type { SectionRead, Status, Verdict } from "./api";
import type { RunStatus } from "./runs";

export const STATUS_LABELS: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  awaiting_sign_off: "Waiting for sign-off",
  decided: "Decided",
  needs_handler: "Left for a handler",
};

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
