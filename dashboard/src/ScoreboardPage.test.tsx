import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ScoreboardPage } from "./ScoreboardPage";

const measures = {
  decision_accuracy: "0.8400",
  accuracy: "0.7600",
  cost_of_mistakes: "2752.01",
  straight_through: "0.8000",
  cost_per_claim: "0.000600",
  milliseconds_per_claim: 9400,
  run_milliseconds: 83_000,
  grade: "1.50",
};

const finished = {
  run_id: "evaluation-1a2b3c4d",
  set_name: "evaluation",
  tiny: false,
  claim_count: 25,
  status: "finished",
  agents: 25,
  model: "openai/gpt-6-luna",
  effort: "low",
  version: 1,
  started_at: "2026-11-26T10:15:30Z",
  measures,
  judge_cost: "0.000500",
};

const running = {
  ...finished,
  run_id: "evaluation-5e6f7a8b",
  set_name: "held_out",
  tiny: true,
  claim_count: 5,
  status: "running",
  agents: 5,
  measures: null,
};

const stopped = {
  ...finished,
  run_id: "evaluation-9c0d1e2f",
  status: "stopped",
  measures: { ...measures, run_milliseconds: null },
};

function backend(
  evaluations: object[],
  start = () => Response.json({}, { status: 202 }),
) {
  return vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
    (_, init) =>
      Promise.resolve(
        init?.method === "POST" ? start() : Response.json(evaluations),
      ),
  );
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

async function show(fetchMock: ReturnType<typeof backend>) {
  vi.stubGlobal("fetch", fetchMock);
  render(<ScoreboardPage />);
  await act(() => vi.advanceTimersByTimeAsync(0));
}

const row = (name: RegExp) => within(screen.getByRole("row", { name }));

it("lists each evaluation with its settings and every measure", async () => {
  await show(backend([running, finished, stopped]));
  const headers = screen
    .getAllByRole("columnheader")
    .map((header) => header.textContent);
  expect(headers.slice(2)).toEqual([
    "Decision accuracy",
    "Accuracy",
    "Judge's grade, of 3",
    "Cost of mistakes",
    "Straight-through",
    "Cost per claim",
    "Time per claim",
    "Run time",
  ]);
  const cells = row(/Evaluation set.*Finished/)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
  expect(cells[0]).toContain("Claims: 25. Agents at once: 25.");
  expect(cells[0]).toContain("Version 1: openai/gpt-6-luna, effort low");
  expect(cells.slice(1)).toEqual([
    "Finished",
    "84%",
    "76%",
    "1.50",
    "$2,752.01",
    "80%",
    "$0.000600",
    "9.4 s",
    "1 min 23 s",
  ]);
  expect(
    row(/Evaluation set.*Finished/)
      .getByRole("link")
      .getAttribute("href"),
  ).toBe("#/evaluations/evaluation-1a2b3c4d");
  expect(row(/Stopped/).getByText("Not finished")).toBeDefined();
  const working = row(/Held-out set, tiny/);
  expect(working.getByText("Running")).toBeDefined();
  expect(working.queryByText("84%")).toBeNull();
});

it("asks again every 3 seconds", async () => {
  const fetchMock = backend([]);
  await show(fetchMock);
  expect(
    screen.getByText("No evaluations yet. Start one above."),
  ).toBeDefined();
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

it("says so when the evaluations cannot be loaded", async () => {
  await show(vi.fn(() => Promise.resolve(new Response("", { status: 500 }))));
  expect(
    screen.getByText("The evaluations could not be loaded."),
  ).toBeDefined();
});

async function press() {
  fireEvent.click(screen.getByRole("button", { name: "Start evaluation" }));
  await act(() => vi.advanceTimersByTimeAsync(0));
}

function posted(fetchMock: ReturnType<typeof backend>) {
  return fetchMock.mock.calls
    .filter(([, init]) => init?.method === "POST")
    .map(([url, init]) => [url, JSON.parse(init?.body as string) as unknown]);
}

it("starts an evaluation of all the evaluation set with 3 agents", async () => {
  const fetchMock = backend([]);
  await show(fetchMock);
  await press();
  expect(posted(fetchMock)).toEqual([
    ["/api/evaluations", { set_name: "evaluation", tiny: false, agents: 3 }],
  ]);
});

it("starts the set, claims and agents that were chosen", async () => {
  const fetchMock = backend([]);
  await show(fetchMock);
  const choose = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  choose("Set", "held_out");
  choose("Claims", "tiny");
  choose("Claim agents at once", "5");
  await press();
  expect(posted(fetchMock)).toEqual([
    ["/api/evaluations", { set_name: "held_out", tiny: true, agents: 5 }],
  ]);
});

it("shows why an evaluation was refused", async () => {
  const detail = "A dispatch or an evaluation is already running.";
  await show(backend([], () => Response.json({ detail }, { status: 409 })));
  await press();
  expect(screen.getByRole("alert").textContent).toBe(detail);
});
