import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { InstructionsPage } from "./InstructionsPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the claim agent's instructions", async () => {
  const fetchMock = vi.fn<(url: string) => Promise<Response>>(() =>
    Promise.resolve(new Response("You work one claim.")),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<InstructionsPage />);
  expect(await screen.findByText("You work one claim.")).toBeDefined();
  expect(screen.getByText("Agent instructions")).toBeDefined();
  expect(screen.getByText("Working a claim")).toBeDefined();
  expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
    "/api/instructions/claim",
  ]);
});

it("says so when the instructions cannot be loaded", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response("", { status: 500 }))),
  );
  render(<InstructionsPage />);
  expect(
    await screen.findByText("The instructions could not be loaded."),
  ).toBeDefined();
});
