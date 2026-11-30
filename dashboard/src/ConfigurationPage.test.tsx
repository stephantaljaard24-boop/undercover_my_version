import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ConfigurationPage } from "./ConfigurationPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const first = {
  version: 1,
  instructions: "Decide the claim.",
  model: "openai/gpt-6-luna",
  effort: "low",
  reason: "The claim agent as it was.",
  proposed_by: null,
  approved_by: null,
  created_at: "2026-11-30T09:00:00Z",
  based_on: null,
  standing: "current",
  changed: [],
  held_out: null,
};

const second = {
  ...first,
  version: 2,
  instructions: "Decide the claim with care.",
  effort: "medium",
  reason: "More care should help.",
  proposed_by: "The improver",
  approved_by: "Dana Whitfield",
  based_on: 1,
  standing: "rolled_back",
  changed: ["instructions", "effort"],
  held_out: {
    runs: 2,
    accuracy: "0.8800",
    grade: "1.40",
    cost_per_claim: "0.002100",
    seconds_per_claim: "64.0",
  },
};

const diff = {
  version: 2,
  based_on: 1,
  model_before: "openai/gpt-6-luna",
  model_after: "openai/gpt-6-luna",
  effort_before: "low",
  effort_after: "medium",
  lines: [
    { change: "removed", text: "Decide the claim." },
    { change: "added", text: "Decide the claim with care." },
    { change: "same", text: "Explain it." },
  ],
};

const firstDiff = { ...diff, version: 1, based_on: null, lines: [] };

function backend() {
  return vi.fn((url: string) => {
    if (url === "/api/versions/2/diff")
      return Promise.resolve(Response.json(diff));
    if (url === "/api/versions/1/diff")
      return Promise.resolve(Response.json(firstDiff));
    return Promise.resolve(Response.json([second, first]));
  });
}

it("shows the current version and every version with its status", async () => {
  vi.stubGlobal("fetch", backend());
  render(<ConfigurationPage version={null} />);
  const current = await screen.findByRole("region", {
    name: "Current version",
  });
  expect(within(current).getByText("Decide the claim.")).toBeDefined();
  expect(within(current).getByText("Nobody: it was seeded")).toBeDefined();
  const table = screen.getByRole("table", { name: "Versions" });
  const row = within(table).getByRole("row", { name: /Version 2/ });
  expect(within(row).getByText("Rolled back")).toBeDefined();
  expect(within(row).getByText("Instructions, Reasoning effort")).toBeDefined();
  expect(within(row).getByText("Approved by Dana Whitfield")).toBeDefined();
  expect(row.textContent).toContain("Accuracy 88%");
  expect(row.textContent).toContain("Grade 1.40");
  expect(row.textContent).toContain("Cost $0.002100");
  expect(row.textContent).toContain("Time 64.0 s");
  const first = within(table).getByRole("row", { name: /Version 1/ });
  expect(within(first).getByText("No round has scored it.")).toBeDefined();
  expect(
    await screen.findByText("Version 1 is the first, so it changed nothing"),
  ).toBeDefined();
});

it("shows what a chosen version changed from the one it came from", async () => {
  vi.stubGlobal("fetch", backend());
  render(<ConfigurationPage version={2} />);
  const changes = await screen.findByRole("region", {
    name: "What the version changed",
  });
  expect(
    within(changes).getByText("Version 2: changed from version 1"),
  ).toBeDefined();
  expect(within(changes).getByText("low to medium")).toBeDefined();
  expect(
    within(changes).getByText("openai/gpt-6-luna (unchanged)"),
  ).toBeDefined();
  expect(within(changes).getByText("+ Lines added: 1")).toBeDefined();
  expect(within(changes).getByText("− Lines removed: 1")).toBeDefined();
  const lines = within(changes).getAllByRole("listitem");
  expect(lines.map((line) => line.className)).toEqual([
    "removed",
    "added",
    "same",
  ]);
});

it("says so when the versions cannot be loaded", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response("", { status: 500 }))),
  );
  render(<ConfigurationPage version={null} />);
  expect(
    await screen.findByText("The configuration could not be loaded."),
  ).toBeDefined();
});
