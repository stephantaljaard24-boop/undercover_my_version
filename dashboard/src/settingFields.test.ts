import { expect, it } from "vitest";
import {
  changesBetween,
  settingsFrom,
  shiftPoint,
  typedOf,
} from "./settingFields";
import { STARTING } from "./settings-stand-in";

it.each([
  ["0.15", 2, "15"],
  ["0.6", 2, "60"],
  ["1", 2, "100"],
  ["0", 2, "0"],
  ["0.025", 2, "2.5"],
  ["15", -2, "0.15"],
  ["5", -2, "0.05"],
  ["100", -2, "1"],
  ["2.5", -2, "0.025"],
  [".5", -2, "0.005"],
])("moves the point of %s by %i places to %s", (value, places, moved) => {
  expect(shiftPoint(value, places)).toBe(moved);
});

it("shows shares as percentages and takes them back", () => {
  const typed = typedOf(STARTING);
  expect(typed.approval_limit).toBe("1000.00");
  expect(typed["floors.accuracy"]).toBe("60");
  expect(typed["tolerance.cost_per_claim"]).toBe("100");
  expect(typed["noise.grade"]).toBe("0.15");
  expect(typed.round_limit).toBe("0.50");
  expect(settingsFrom(typed)).toEqual(STARTING);
});

it("says each change in words", () => {
  const after = { ...STARTING, approval_limit: 50000, agents: 10 };
  expect(changesBetween(STARTING, after)).toEqual([
    "Approval limit: $1,000.00 to $500.00",
    "Claim agents at once in a round's evaluations: 25 to 10",
  ]);
  const looser = {
    ...STARTING,
    tolerance: { ...STARTING.tolerance, seconds_per_claim: "0.5" },
  };
  expect(changesBetween(STARTING, looser)).toEqual([
    "Time per claim, tolerance: 25% to 50%",
  ]);
  expect(changesBetween(STARTING, STARTING)).toEqual([]);
});
