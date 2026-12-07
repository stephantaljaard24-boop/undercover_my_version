import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import type { Step } from "./api";
import { StepList } from "./StepList";

afterEach(cleanup);

const plans = {
  file: "plans.yaml",
  system: "Policy administration",
  owner: "Plans team",
  reviewed: "2026-03-01",
};

let next = 0;

/** A step as the page has it. */
function step(
  kind: Step["kind"],
  text: string,
  extra: Partial<Step> = {},
): Step {
  next += 1;
  return { id: next, kind, text, source: null, refused_by: null, ...extra };
}

function show(...steps: Step[]) {
  render(<StepList steps={steps} />);
  return within(screen.getByRole("region", { name: "What the agent did" }));
}

it("says when there is nothing yet", () => {
  show();
  expect(screen.getByText("Nothing yet.")).toBeDefined();
});

it("shows a tool call by the name its route gives it, then its arguments", () => {
  const list = show(
    step("tool_call", 'get_claim {"claim_id": "CLM-1001"}'),
    step("tool_call", 'undercover-app___get_policy {"policy_id": "POL-2001"}'),
  );
  expect(list.getAllByText("Tool call")).toHaveLength(2);
  expect(list.getByText("get_claim").tagName).toBe("STRONG");
  expect(list.getByText("undercover-app___get_policy").tagName).toBe("STRONG");
  expect(list.getByText(/"claim_id": "CLM-1001"/)).toBeDefined();
});

it("shows a lookup as what was looked up and the file it came from", () => {
  const list = show(
    step("lookup", "the premium plan", { source: plans }),
    step("lookup", "the documents for zzzz"),
  );
  expect(list.getAllByText("Lookup")).toHaveLength(2);
  expect(list.getByText(/Looked up the premium plan/).textContent).toContain(
    "in plans.yaml, from Policy administration",
  );
  expect(list.getByText(/and found nothing in any file/)).toBeDefined();
});

it("shows what a memory search found and what a memory save kept", () => {
  const list = show(
    step(
      "memory_search",
      "Searched the memory for earlier claims:\nClaim CLM-0412",
    ),
    step("memory_save", "Saved to the memory:\nDecision on claim CLM-1001"),
  );
  expect(list.getByText("Memory search")).toBeDefined();
  expect(list.getByText(/Claim CLM-0412/)).toBeDefined();
  expect(list.getByText("Memory save")).toBeDefined();
  expect(list.getByText(/Decision on claim CLM-1001/)).toBeDefined();
});

it("shows a refusal of the record, then the agent's next attempt", () => {
  const list = show(
    step("tool_call", "ClaimDecision {}"),
    step(
      "refusal",
      "Claims manual section 14: a decision record needs a calculation",
    ),
    step("tool_call", "calculate_payout {}"),
    step("reply", "Decision recorded."),
  );
  const items = list.getAllByRole("listitem");
  expect(items.map((item) => item.className)).toEqual([
    "step-tool_call",
    "step-refusal",
    "step-tool_call",
    "step-reply",
  ]);
  expect(within(items[1]).getByText("Record refused")).toBeDefined();
});

it("labels a refusal by the Gateway as the Gateway's, and any other plainly", () => {
  const list = show(
    step("refusal", "The Gateway refused this call: over the limit", {
      refused_by: "gateway",
    }),
    step("refusal", "CLM-0000 not found"),
    step("error", "Attempt 1 failed"),
  );
  expect(list.getByText("Refused by the Gateway")).toBeDefined();
  expect(list.getByText("Refused")).toBeDefined();
  expect(list.getByText("Error")).toBeDefined();
});

it("puts what the model wrote between double asterisks in bold", () => {
  const list = show(step("reply", "The claim is **covered** in full."));
  expect(list.getByText("covered").tagName).toBe("STRONG");
});
