/** The versions of the claim agent's configuration, and what each changed. */
import { get } from "./http";

export type Standing = "current" | "kept" | "rolled_back" | "under_test";
export type Part = "instructions" | "model" | "effort";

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
