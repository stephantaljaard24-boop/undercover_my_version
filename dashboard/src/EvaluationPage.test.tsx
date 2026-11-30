import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { EvaluationPage } from "./EvaluationPage";

const claim = {
  claim_id: "CLM-0a1b2c3d",
  original_id: "CLM-1001",
  status: "decided",
  decision: "approve",
  payout: "420.00",
  explanation: "The delay was long enough.",
  handler_decision: "approve",
  handler_payout: "420.00",
  miss: false,
  started_at: "2026-11-26T10:15:30Z",
  cost: "0.000532",
  milliseconds: 4200,
  grade: {
    letter: "B",
    grade: "2.02",
    same_grounds: true,
    same_section: false,
  },
};

const evaluation = {
  run_id: "evaluation-1a2b3c4d",
  set_name: "held_out",
  tiny: true,
  claim_count: 3,
  status: "finished",
  agents: 5,
  model: "openai/gpt-6-luna",
  effort: "low",
  started_at: "2026-11-26T10:15:30Z",
  measures: {
    decision_accuracy: "0.6667",
    accuracy: "0.3333",
    cost_of_mistakes: "1550.00",
    straight_through: "0.6667",
    cost_per_claim: "0.000200",
    milliseconds_per_claim: 1400,
    run_milliseconds: 6000,
    grade: "1.50",
  },
  judge_cost: "0.000040",
  version: 1,
  claims: [
    claim,
    {
      ...claim,
      claim_id: "CLM-1b2c3d4e",
      original_id: "CLM-1002",
      decision: "decline",
      payout: "0.00",
      miss: true,
    },
    {
      ...claim,
      claim_id: "CLM-2c3d4e5f",
      original_id: "CLM-1003",
      status: "needs_handler",
      decision: null,
      payout: null,
      explanation: null,
      handler_payout: "99.00",
      miss: true,
      grade: null,
    },
  ],
};

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

async function show(body: object) {
  const fetchMock = vi.fn<(url: string) => Promise<Response>>(() =>
    Promise.resolve(Response.json(body)),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<EvaluationPage runId="evaluation-1a2b3c4d" />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  return fetchMock;
}

const row = (name: RegExp) => within(screen.getByRole("row", { name }));

it("shows the evaluation, its settings and its measures", async () => {
  const fetchMock = await show(evaluation);
  expect(fetchMock.mock.calls[0]?.[0]).toBe(
    "/api/evaluations/evaluation-1a2b3c4d",
  );
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Held-out set, tiny Finished",
  );
  expect(document.querySelector(".page-header p")?.textContent).toMatch(
    /Claim agents at once: 5\. Version 1, model openai\/gpt-6-luna/,
  );
  const measures = within(screen.getByRole("region", { name: "Measures" }));
  const figure = (label: string) =>
    measures.getByText(label).nextSibling?.textContent;
  expect(figure("Decision accuracy")).toBe("67%");
  expect(figure("Cost of mistakes")).toBe("$1,550.00");
  expect(figure("Run time")).toBe("6.0 s");
  expect(figure("Judge's grade, of 3")).toBe("1.50");
  expect(figure("Judge's cost")).toBe("$0.000040");
});

it("shows each claim's grade with its two checks", async () => {
  await show(evaluation);
  const cells = (name: RegExp) =>
    row(name)
      .getAllByRole("cell")
      .slice(4, 7)
      .map((cell) => cell.textContent);
  expect(cells(/CLM-0a1b2c3d/)).toEqual(["B 2.02", "Yes", "No"]);
  expect(cells(/CLM-2c3d4e5f/)).toEqual(["Not graded", "", ""]);
});

it("puts the handler's answer beside the agent's and marks the misses", async () => {
  await show(evaluation);
  expect(screen.getByText(/Misses: 2 of 3\./)).toBeDefined();
  const right = row(/CLM-0a1b2c3d/);
  expect(right.getAllByText("$420.00")).toHaveLength(2);
  expect(right.queryByText("Miss")).toBeNull();
  expect(right.getByText("The delay was long enough.")).toBeDefined();
  expect(right.getByText("CLM-1001")).toBeDefined();
  expect(right.getByRole("link").getAttribute("href")).toBe(
    "#/claims/CLM-0a1b2c3d",
  );
  expect(row(/CLM-1b2c3d4e/).getByText("Miss")).toBeDefined();
  expect(row(/CLM-1b2c3d4e/).getByText("Declined")).toBeDefined();
  expect(row(/CLM-2c3d4e5f/).getByText("Not decided")).toBeDefined();
  expect(row(/CLM-2c3d4e5f/).getByText("$99.00")).toBeDefined();
});

it("stops asking once the evaluation has ended", async () => {
  const fetchMock = await show(evaluation);
  await act(() => vi.advanceTimersByTimeAsync(10_000));
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

it("shows no measures while it runs, and keeps watching", async () => {
  const fetchMock = await show({
    ...evaluation,
    status: "running",
    measures: null,
    claims: [{ ...claim, miss: null, decision: null, payout: null }],
  });
  expect(
    screen.getByText("The measures appear when the evaluation ends."),
  ).toBeDefined();
  expect(screen.queryByText("Miss", { selector: ".pill" })).toBeNull();
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

it("says so when the evaluation cannot be loaded", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response("", { status: 404 }))),
  );
  render(<EvaluationPage runId="evaluation-none" />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(screen.getByText("The evaluation could not be loaded.")).toBeDefined();
});
