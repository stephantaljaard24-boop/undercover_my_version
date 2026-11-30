/** The versions of the claim agent's configuration, and what each changed. */
import { get } from "./http";

export type Standing = "current" | "kept" | "rolled_back" | "under_test";
export type Part = "instructions" | "model" | "effort";

/** A version's average scores over the whole-set evaluations rounds ran. */
export interface Scores {
  runs: number;
  /** From "0.0000" to "1.0000". */
  accuracy: string;
  /** From "0.00" to "3.00", or null when no run has a grade. */
  grade: string | null;
  cost_per_claim: string;
  seconds_per_claim: string;
}

export interface Version {
  version: number;
  instructions: string;
  model: string;
  effort: string;
  reason: string;
  proposed_by: string | null;
  approved_by: string | null;
  created_at: string;
  /** The version it was proposed from, or null for the first. */
  based_on: number | null;
  standing: Standing;
  changed: Part[];
  /** Null until a round has scored it. */
  held_out: Scores | null;
}

export interface Recipe {
  version: number;
  text: string;
  reason: string;
  proposed_by: string | null;
  approved_by: string | null;
  created_at: string;
  based_on: number | null;
}

export interface RecipeDiff {
  version: number;
  based_on: number | null;
  lines: DiffLine[];
}

export interface DiffLine {
  change: "added" | "removed" | "same";
  text: string;
}

export interface VersionDiff {
  version: number;
  based_on: number | null;
  model_before: string;
  model_after: string;
  effort_before: string;
  effort_after: string;
  lines: DiffLine[];
}

/** Every version, newest first. */
export async function fetchVersions(): Promise<Version[]> {
  return get<Version[]>("/api/versions");
}

export async function fetchVersionDiff(version: number): Promise<VersionDiff> {
  return get<VersionDiff>(`/api/versions/${String(version)}/diff`);
}

/** Every version of the recipe, newest first. */
export async function fetchRecipes(): Promise<Recipe[]> {
  return get<Recipe[]>("/api/recipes");
}

export async function fetchRecipeDiff(version: number): Promise<RecipeDiff> {
  return get<RecipeDiff>(`/api/recipes/${String(version)}/diff`);
}
