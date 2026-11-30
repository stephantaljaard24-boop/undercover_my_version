/** The platform's settings as the backend keeps them. Amounts are whole cents. */
import { get, put } from "./http";
import { toCents, toDollars } from "./money";

export type Measure =
  "accuracy" | "grade" | "cost_per_claim" | "seconds_per_claim";

/** The numbers other than money are the backend's decimal text. */
export interface Settings {
  approval_limit: number;
  floors: { accuracy: string; grade: string };
  noise: Record<Measure, string>;
  tolerance: Record<Measure, string>;
  round_limit: number;
  agents: number;
}

export interface SettingsChange {
  settings: Settings;
  /** Null for the starting settings. */
  changed_by: string | null;
  changed_at: string;
}

export interface AllowedModel {
  model: string;
  efforts: string[];
  /** Dollars per million tokens. */
  input_price: string;
  output_price: string;
}

export interface SettingsView {
  settings: Settings;
  history: SettingsChange[];
  models: AllowedModel[];
}

type SettingsWire = Omit<Settings, "approval_limit" | "round_limit"> & {
  approval_limit: string;
  round_limit: string;
};

type ViewWire = Omit<SettingsView, "settings" | "history"> & {
  settings: SettingsWire;
  history: (Omit<SettingsChange, "settings"> & { settings: SettingsWire })[];
};

export function settingsOf(wire: SettingsWire): Settings {
  return {
    ...wire,
    approval_limit: toCents(wire.approval_limit),
    round_limit: toCents(wire.round_limit),
  };
}

export async function fetchSettings(): Promise<SettingsView> {
  const view = await get<ViewWire>("/api/settings");
  return {
    ...view,
    settings: settingsOf(view.settings),
    history: view.history.map((change) => ({
      ...change,
      settings: settingsOf(change.settings),
    })),
  };
}

export async function saveSettings(settings: Settings): Promise<void> {
  await put("/api/settings", {
    ...settings,
    approval_limit: toDollars(settings.approval_limit),
    round_limit: toDollars(settings.round_limit),
  });
}
