/** The starting settings, as the tests have the backend give them. */
import type { Settings } from "./settings";

export const STARTING: Settings = {
  approval_limit: 100_000,
  floors: { accuracy: "0.6", grade: "1" },
  noise: {
    accuracy: "0.1",
    grade: "0.15",
    cost_per_claim: "0.15",
    seconds_per_claim: "0.15",
  },
  tolerance: {
    accuracy: "0.1",
    grade: "0.15",
    cost_per_claim: "1",
    seconds_per_claim: "0.25",
  },
  round_limit: 50,
  agents: 25,
};

/** The settings as the API sends them, with amounts as dollars. */
export const STARTING_WIRE = {
  ...STARTING,
  approval_limit: "1000.00",
  round_limit: "0.50",
};
