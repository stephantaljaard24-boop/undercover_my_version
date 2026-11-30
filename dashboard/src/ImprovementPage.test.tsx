import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { Handler } from "./api";
import { DANA, MARCUS } from "./auth-stand-in";
import { ImprovementPage } from "./ImprovementPage";
import { MeContext } from "./me";
import { STARTING_WIRE } from "./settings-stand-in";

const scores = (accuracy: string, grade: string | null) => ({
  runs: 2,
  accuracy,
  grade,
  cost_per_claim: "0.001900",
  seconds_per_claim: "60.0",
});

const version = (number: number, standing: string, held: object | null) => ({
  version: number,
  instructions: "Decide.",
  model: "openai/gpt-6-luna",
  effort: "low",
  reason: "Made.",
  proposed_by: null,
  approved_by: null,
  created_at: "2026-11-30T09:00:00Z",
  based_on: number > 1 ? 1 : null,
  standing,
  changed: [],
  held_out: held,
});

const recipes = [
  {
    version: 2,
    text: "1. Read.",
    reason: "Shorter.",
    proposed_by: "The improver",
    approved_by: "Dana Whitfield",
    created_at: "2026-11-30T11:00:00Z",
    based_on: 1,
  },
  {
    version: 1,
    text: "1. Call.",
    reason: "The first.",
    proposed_by: null,
    approved_by: null,
    created_at: "2026-11-30T09:00:00Z",
    based_on: null,
  },
];

const change = {
  number: 1,
  kind: "change",
  reason: "Approvals went where declines belong.",
  model: "openai/gpt-6-luna",
  effort: "medium",
  model_before: "openai/gpt-6-luna",
  effort_before: "low",
  lines: [{ change: "added", text: "Check exclusions first." }],
  approved: null as boolean | null,
  decided_by: null as string | null,
  decided_at: null as string | null,
  rejection: null as string | null,
  saved: null as number | null,
};

const newRecipe = {
  ...change,
  number: 2,
  kind: "recipe",
  reason: "One mistake at a time.",
  model: null,
  effort: null,
  model_before: null,
  effort_before: null,
  lines: [{ change: "removed", text: "Add a rule for each mistake." }],
};

const round = {
  round_id: "round-1a2b3c4d",
  stage: "first_evaluations",
  started_by: "Dana Whitfield",
  started_at: "2026-11-30T10:00:00Z",
  finished_at: null as string | null,
  recipe_version: 1,
  base_version: 1,
  settings: STARTING_WIRE,
  tried_version: null as number | null,
  kept: null as boolean | null,
  why: null as string | null,
  before: null as object | null,
  after: null as object | null,
  new_recipe: null,
  ending: null as string | null,
  cost: "0.120000",
  progress: 2,
  evaluations: [],
  proposals: [] as (typeof change)[],
};

const approved = {
  ...change,
  saved: 2,
  approved: true,
  decided_by: "Dana Whitfield",
  decided_at: "2026-11-30T10:20:00Z",
};

const kept = {
  ...round,
  round_id: "round-kept0000",
  stage: "finished",
  tried_version: 2,
  kept: true,
  why: "Accuracy improved.",
  before: scores("0.6400", "1.20"),
  after: scores("0.8000", "1.30"),
  ending: "The improver finished.",
  proposals: [approved],
};

const rolledBack = {
  ...kept,
  round_id: "round-rolled00",
  tried_version: 3,
  kept: false,
  why: "Time per claim got worse.",
  proposals: [
    {
      ...change,
      approved: false,
      decided_by: "Dana Whitfield",
      decided_at: "2026-11-30T09:20:00Z",
      rejection: "Too vague.",
    },
    { ...approved, number: 2 },
  ],
};

const nothingTried = {
  ...round,
  round_id: "round-nothing0",
  stage: "finished",
  ending: "The improver finished without trying a version.",
};

function backend(
  rounds: object[],
  refusal?: string,
  versions: object[] = [version(1, "current", null)],
) {
  return vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === "POST")
      return Promise.resolve(
        refusal
          ? Response.json({ detail: refusal }, { status: 409 })
          : Response.json({}, { status: 202 }),
      );
    const answers: Record<string, unknown> = {
      "/api/rounds": rounds,
      "/api/versions": versions,
      "/api/recipes": recipes,
      "/api/settings": {
        settings: STARTING_WIRE,
        history: [],
        models: [],
      },
    };
    const diff = /^\/api\/recipes\/(\d)\/diff$/.exec(url)?.[1];
    return Promise.resolve(
      Response.json(
        diff
          ? {
              version: Number(diff),
              based_on: diff === "1" ? null : 1,
              lines: [{ change: "added", text: `Recipe line ${diff}` }],
            }
          : answers[url],
      ),
    );
  });
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

async function tick(milliseconds = 0) {
  await act(() => vi.advanceTimersByTimeAsync(milliseconds));
}

async function show(fetchMock: ReturnType<typeof vi.fn>, me: Handler = DANA) {
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MeContext value={me}>
      <ImprovementPage />
    </MeContext>,
  );
  await tick();
}

const panel = () => within(screen.getByRole("region", { name: "Round" }));
const posts = (fetchMock: ReturnType<typeof backend>) =>
  fetchMock.mock.calls
    .filter(([, init]) => init?.method === "POST")
    .map(([url, init]) => [url, init?.body]);
const click = async (name: string) => {
  fireEvent.click(screen.getByRole("button", { name }));
  await tick();
};

it.each([
  ["first_evaluations", "First evaluationsNow: 2 of 3"],
  ["improving", "Improver workingNow"],
  ["change_waiting", "Change waiting for approvalNow"],
  ["evaluating", "EvaluationsNow: 2 of 3"],
  ["verdict", "VerdictNow"],
  ["recipe_waiting", "Recipe waiting for approvalNow"],
  ["stopped", "Stopped"],
  ["finished", "Finished"],
])("marks where a round at %s has got to", async (stage, current) => {
  await show(backend([{ ...round, stage }]));
  const steps = within(
    panel().getByRole("list", { name: "Where the round is" }),
  ).getAllByRole("listitem");
  expect(steps).toHaveLength(7);
  const marked = steps.filter(
    (step) => step.getAttribute("aria-current") === "step",
  );
  expect(marked.map((step) => step.textContent)).toEqual([current]);
});

it.each([
  [
    "an open round",
    { ...round, stage: "evaluating", progress: 1 },
    ["Done", "Done", "Done", "Now: 1 of 3", "Next", "Next", "Next"],
  ],
  [
    "a finished round",
    kept,
    ["Done", "Done", "Done", "Done", "Done", "Not done", ""],
  ],
  [
    "a round stopped before any proposal",
    { ...round, stage: "stopped" },
    [
      "Not done",
      "Not done",
      "Not done",
      "Not done",
      "Not done",
      "Not done",
      "",
    ],
  ],
])("says where each stage of %s stands", async (_, shown, states) => {
  await show(backend([shown]));
  const steps = within(
    panel().getByRole("list", { name: "Where the round is" }),
  ).getAllByRole("listitem");
  expect(steps.map((step) => step.lastElementChild?.textContent)).toEqual(
    states,
  );
});

it("shows the open round's settings, recipe and cost, and watches it", async () => {
  const fetchMock = backend([round]);
  await show(fetchMock);
  expect(panel().getByText("$0.120000 of $0.50")).toBeDefined();
  const rule = panel().getByRole("table", { name: "The round's rule" });
  expect(
    within(rule)
      .getAllByRole("row")
      .map((row) => row.textContent),
  ).toEqual([
    "MeasureFloorNoiseTolerance",
    "Accuracy60%10 points10 points",
    "Judge's grade10.150.15",
    "Cost per claimNone15%100%",
    "Time per claimNone15%25%",
  ]);
  expect(panel().queryByRole("button", { name: "Start a round" })).toBeNull();
  const asked = fetchMock.mock.calls.length;
  await tick(2000);
  expect(fetchMock.mock.calls.length).toBeGreaterThan(asked);
});

it("asks less often while a round waits for a handler", async () => {
  const waiting = { ...round, stage: "change_waiting", proposals: [change] };
  const fetchMock = backend([waiting]);
  await show(fetchMock);
  const asked = fetchMock.mock.calls.length;
  await tick(4999);
  expect(fetchMock.mock.calls).toHaveLength(asked);
  await tick(1);
  expect(fetchMock.mock.calls.length).toBeGreaterThan(asked);
});

it("shows a waiting change and approves it after a confirmation", async () => {
  const waiting = { ...round, stage: "change_waiting", proposals: [change] };
  const fetchMock = backend([waiting]);
  await show(fetchMock);
  const proposal = within(
    screen.getByRole("region", { name: "Waiting for approval" }),
  );
  expect(proposal.getByText("A change waits for approval")).toBeDefined();
  expect(proposal.getByText(change.reason)).toBeDefined();
  expect(proposal.getByText("openai/gpt-6-luna (unchanged)")).toBeDefined();
  expect(proposal.getByText("medium")).toBeDefined();
  expect(proposal.getByText("Check exclusions first.")).toBeDefined();
  await click("Approve");
  const dialog = within(screen.getByRole("dialog"));
  expect(posts(fetchMock)).toEqual([]);
  fireEvent.click(dialog.getByRole("button", { name: "Approve" }));
  await tick();
  expect(posts(fetchMock)).toEqual([
    ["/api/rounds/round-1a2b3c4d/proposals/1/approve", undefined],
  ]);
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("rejects a new recipe only once a reason is given", async () => {
  const waiting = {
    ...round,
    stage: "recipe_waiting",
    proposals: [approved, newRecipe],
  };
  const fetchMock = backend([waiting]);
  await show(fetchMock);
  expect(screen.getByText("A new recipe waits for approval")).toBeDefined();
  expect(screen.queryByText("Reasoning effort")).toBeNull();
  await click("Reject");
  const dialog = within(screen.getByRole("dialog"));
  const confirm = dialog.getByRole<HTMLButtonElement>("button", {
    name: "Reject",
  });
  expect(confirm.disabled).toBe(true);
  fireEvent.change(dialog.getByRole("textbox"), { target: { value: "  " } });
  expect(confirm.disabled).toBe(true);
  fireEvent.change(dialog.getByRole("textbox"), {
    target: { value: "Keep the last step. " },
  });
  fireEvent.click(confirm);
  await tick();
  expect(posts(fetchMock)).toEqual([
    [
      "/api/rounds/round-1a2b3c4d/proposals/2/reject",
      JSON.stringify({ reason: "Keep the last step." }),
    ],
  ]);
});

it("says why a decision is refused, and can be left", async () => {
  const waiting = { ...round, stage: "change_waiting", proposals: [change] };
  await show(backend([waiting], "A dispatch is already running."));
  await click("Approve");
  const dialog = within(screen.getByRole("dialog"));
  fireEvent.click(dialog.getByRole("button", { name: "Approve" }));
  await tick();
  expect(dialog.getByText("A dispatch is already running.")).toBeDefined();
  fireEvent.click(dialog.getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  await click("Reject");
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("stops the open round after a confirmation", async () => {
  const fetchMock = backend([{ ...round, stage: "improving" }]);
  await show(fetchMock);
  await click("Stop the round");
  expect(posts(fetchMock)).toEqual([]);
  await click("Cancel");
  await click("Stop the round");
  await click("Stop");
  expect(posts(fetchMock)).toEqual([
    ["/api/rounds/round-1a2b3c4d/stop", undefined],
  ]);
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("shows kept and rolled back rounds with their scores and decisions", async () => {
  await show(backend([kept, rolledBack, nothingTried]));
  const verdict = within(panel().getByRole("region", { name: "Verdict" }));
  expect(verdict.getByText("Kept")).toBeDefined();
  expect(verdict.getByText("Accuracy improved.")).toBeDefined();
  const accuracy = verdict.getByRole("row", { name: /Accuracy/ });
  expect(accuracy.textContent).toBe("Accuracy64%80%");
  const table = within(screen.getByRole("table", { name: "Rounds" }));
  const rows = table.getAllByRole("row").slice(1);
  expect(rows).toHaveLength(3);
  expect(rows[0]?.textContent).toContain("Version 2");
  expect(rows[0]?.textContent).toContain("Effort medium");
  expect(rows[0]?.textContent).toContain("Accuracy 64% to 80%");
  expect(rows[0]?.textContent).toContain(
    "Dana Whitfield approved a change (saved as version 2)",
  );
  expect(rows[0]?.textContent).toContain("$0.120000");
  expect(rows[1]?.textContent).toContain("Rolled back");
  expect(rows[1]?.textContent).toContain("Time per claim got worse.");
  expect(rows[1]?.textContent).toContain("rejected a change");
  expect(rows[1]?.textContent).toContain(": Too vague.");
  expect(rows[2]?.textContent).toContain("No version tried");
  expect(rows[2]?.textContent).toContain("Not compared");
  expect(rows[2]?.textContent).toContain("without trying a version");
});

it("shows a rolled back verdict with no scores to compare", async () => {
  const unaffordable = { ...rolledBack, before: null, after: null };
  await show(backend([unaffordable]));
  const verdict = within(panel().getByRole("region", { name: "Verdict" }));
  expect(verdict.getByText("Rolled back")).toBeDefined();
  expect(verdict.queryByRole("table")).toBeNull();
});

it("offers a start when no round is open, and says why it is refused", async () => {
  const fetchMock = backend([kept], "A dispatch is already running.");
  await show(fetchMock);
  await click("Start a round");
  expect(posts(fetchMock)).toEqual([["/api/rounds", undefined]]);
  expect(screen.getByText("A dispatch is already running.")).toBeDefined();
});

it("says what to do before there is any round or score", async () => {
  await show(backend([]));
  expect(panel().getByText(/No rounds yet\. Start one/)).toBeDefined();
  expect(
    screen.getByText("No rounds yet. Each one you start is recorded here."),
  ).toBeDefined();
  expect(screen.getByText(/No version has been scored yet\./)).toBeDefined();
  expect(screen.getByRole("button", { name: "Start a round" })).toBeDefined();
});

it("charts each scored version against the floors", async () => {
  const versions = [
    version(2, "rolled_back", scores("0.8000", null)),
    version(1, "current", scores("0.6400", "1.20")),
    version(3, "under_test", null),
  ];
  await show(backend([], undefined, versions));
  const chart = within(
    screen.getByRole("region", { name: "Scores of each version" }),
  );
  const points = chart.getAllByRole("img").map((p) => p.ariaLabel);
  expect(points).toEqual([
    "Version 1: 64%",
    "Version 2: 80%, rolled back",
    "Version 1: 1.20",
  ]);
  expect(chart.getByText("Floor 60%")).toBeDefined();
  expect(chart.getByText("Floor 1")).toBeDefined();
  const point = chart.getByRole("img", { name: "Version 1: 64%" });
  expect(chart.queryByText("Version 1: 64%")).toBeNull();
  fireEvent.focus(point);
  expect(chart.getByText("Version 1: 64%")).toBeDefined();
  fireEvent.blur(point);
  fireEvent.mouseEnter(point);
  expect(chart.getByText("Version 1: 64%")).toBeDefined();
  fireEvent.mouseLeave(point);
  expect(chart.queryByText("Version 1: 64%")).toBeNull();
});

it("opens each version of the recipe in the diff view", async () => {
  await show(backend([]));
  await tick();
  expect(
    screen.getByText("Recipe version 2: changed from version 1"),
  ).toBeDefined();
  expect(screen.getByText("Recipe line 2")).toBeDefined();
  await click("Version 1");
  await tick();
  expect(screen.getByText("Recipe version 1, the first")).toBeDefined();
  expect(screen.getByText("Recipe line 1")).toBeDefined();
});

it("tells a handler who may not act what they can't do", async () => {
  const waiting = { ...round, stage: "change_waiting", proposals: [change] };
  await show(backend([waiting]), MARCUS);
  expect(
    screen.getByText(/You can't stop this round, or approve/),
  ).toBeDefined();
  expect(
    screen.getByText(/You can't approve or reject the improver's proposals/),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Stop the round" })).toBeNull();
  cleanup();
  await show(backend([]), MARCUS);
  expect(screen.getByText(/You can't start a round/)).toBeDefined();
});

it("says so when the rounds cannot be loaded", async () => {
  await show(vi.fn(() => Promise.resolve(new Response("", { status: 500 }))));
  expect(screen.getByText("The rounds could not be loaded.")).toBeDefined();
});
