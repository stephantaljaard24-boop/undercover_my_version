import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { RunPanel } from "./RunPanel";
import { fetchCurrentDispatch } from "./runs";
import type { Dispatch } from "./runs";

const claim = {
  claim_id: "CLM-1001",
  status: "decided",
  decision: "approve",
  payout: "420.00",
  started_at: "2026-11-26T10:15:30Z",
  cost: "0.000532",
  milliseconds: 4200,
};

const wire = {
  run_id: "dispatch-1a2b3c4d",
  status: "finished",
  agents: 7,
  model: "openai/gpt-6-luna",
  effort: "low",
  claims: [
    claim,
    {
      ...claim,
      claim_id: "CLM-1002",
      status: "waiting",
      decision: null,
      payout: null,
      started_at: null,
      cost: "0.000000",
      milliseconds: 0,
    },
  ],
  cost: "0.000532",
  milliseconds: 125_000,
  run_milliseconds: 9800,
  summary: {
    approved: 3,
    declined: 2,
    referred: 1,
    awaiting_sign_off: [{ claim_id: "CLM-1003", payout: "1500.00" }],
    needs_handler: ["CLM-1004"],
    in_progress: ["CLM-1005"],
    waiting: ["CLM-1006"],
  },
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function stub(body: object | null) {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(Response.json(body))),
  );
}

async function dispatchFrom(body: object): Promise<Dispatch> {
  stub(body);
  const dispatch = await fetchCurrentDispatch();
  if (!dispatch) throw new Error("No dispatch");
  return dispatch;
}

function panel() {
  return within(screen.getByRole("region", { name: "Current dispatch" }));
}

it("shows each claim of the dispatch and where it stands", async () => {
  render(<RunPanel run={await dispatchFrom(wire)} />);
  const first = within(panel().getByRole("row", { name: /CLM-1001/ }));
  expect(first.getByText("Decided")).toBeDefined();
  expect(first.getByText("Approved")).toBeDefined();
  expect(first.getByText("$420.00")).toBeDefined();
  expect(first.getByText("4.2 s")).toBeDefined();
  expect(first.getByText("$0.000532")).toBeDefined();
  expect(first.getByText(/:15:30/)).toBeDefined();
  expect(first.getByRole("link").getAttribute("href")).toBe(
    "#/claims/CLM-1001",
  );
  const second = within(panel().getByRole("row", { name: /CLM-1002/ }));
  expect(second.getByText("Waiting")).toBeDefined();
  expect(second.queryByText("Approved")).toBeNull();
});

it("shows what the dispatch used and how long it took", async () => {
  render(<RunPanel run={await dispatchFrom(wire)} />);
  const total = (label: string) =>
    panel().getByText(label).nextSibling?.textContent;
  expect(total("Model cost")).toBe("$0.000532");
  expect(total("Agent time")).toBe("2 min 5 s");
  expect(total("Run time")).toBe("9.8 s");
  expect(panel().getByText("Finished")).toBeDefined();
  expect(
    screen.getByRole("region", { name: "Current dispatch" }).textContent,
  ).toMatch(/Claim agents at once: 7\. Model: openai\/gpt-6-luna/);
});

it("shows the summary of a finished dispatch", async () => {
  render(<RunPanel run={await dispatchFrom(wire)} />);
  const summary = within(screen.getByRole("region", { name: "Summary" }));
  expect(
    summary.getByText("3 approved, 2 declined, 1 referred."),
  ).toBeDefined();
  expect(summary.getByText("$1,500.00")).toBeDefined();
  const under = (title: string) =>
    summary.getByText(title).nextElementSibling?.textContent;
  expect(under("Payouts waiting for a sign-off")).toBe("CLM-1003 $1,500.00");
  expect(under("Left for a handler")).toBe("CLM-1004");
  expect(under("Still in progress")).toBe("CLM-1005");
  expect(under("Still waiting")).toBe("CLM-1006");
});

it("leaves out the parts of a summary that have nothing in them", async () => {
  const summary = {
    ...wire.summary,
    awaiting_sign_off: [],
    needs_handler: [],
    in_progress: [],
    waiting: [],
  };
  render(<RunPanel run={await dispatchFrom({ ...wire, summary })} />);
  expect(screen.queryByText("Payouts waiting for a sign-off")).toBeNull();
  expect(screen.queryByText("Left for a handler")).toBeNull();
});

it("shows a stopped dispatch with its cost but no run time", async () => {
  const stopped = {
    ...wire,
    status: "stopped",
    run_milliseconds: null,
    summary: null,
    claims: [],
  };
  render(<RunPanel run={await dispatchFrom(stopped)} />);
  expect(panel().getByText("Stopped")).toBeDefined();
  expect(panel().getByText("Model cost")).toBeDefined();
  expect(panel().queryByText("Run time")).toBeNull();
  expect(screen.queryByRole("region", { name: "Summary" })).toBeNull();
  expect(panel().getByText("No claims in this dispatch.")).toBeDefined();
});

it("has no dispatch when there has been none", async () => {
  stub(null);
  expect(await fetchCurrentDispatch()).toBeNull();
});
