import { expect, it } from "vitest";
import { changedWords, replacements } from "./diffWords";
import type { DiffLine } from "./versions";

it.each([
  [
    "a sentence added at the end",
    "Read the policy. Pay what it says. Check the dates.",
    "Read the policy. Pay what it says.",
    ["Read the policy. Pay what it says.", " Check the dates.", ""],
  ],
  [
    "the line it was added to",
    "Read the policy. Pay what it says.",
    "Read the policy. Pay what it says. Check the dates.",
    ["Read the policy. Pay what it says.", "", ""],
  ],
  [
    "a word changed in the middle",
    "Refer when two facts differ.",
    "Refer when any facts differ.",
    ["Refer when", " two", " facts differ."],
  ],
  [
    "a line mostly rewritten",
    "Call the tool, then add a rule for each mistake.",
    "Call the tool and look for gaps in how claims are worked.",
    ["Call the tool, then add a rule for each mistake.", "", ""],
  ],
  [
    "nothing in common",
    "Decline it.",
    "Pay the claim",
    ["Decline it.", "", ""],
  ],
])("marks the words that differ: %s", (_, text, other, parts) => {
  expect(changedWords(text, other)).toEqual(parts);
});

it("pairs lines only where as many were added as removed", () => {
  const lines: DiffLine[] = [
    { change: "same", text: "Goals" },
    { change: "removed", text: "Pay it." },
    { change: "added", text: "Pay it today." },
    { change: "removed", text: "Limits" },
    { change: "added", text: "Limits." },
    { change: "added", text: "No more." },
  ];
  expect([...replacements(lines)]).toEqual([
    [1, "Pay it today."],
    [2, "Pay it."],
  ]);
});
