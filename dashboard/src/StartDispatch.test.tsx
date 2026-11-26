import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { StartDispatch } from "./StartDispatch";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function show(
  answer: () => Response = () => Response.json({}, { status: 202 }),
) {
  const fetchMock = vi.fn<
    (url: string, init?: RequestInit) => Promise<Response>
  >(() => Promise.resolve(answer()));
  vi.stubGlobal("fetch", fetchMock);
  const onStarted = vi.fn();
  render(<StartDispatch onStarted={onStarted} />);
  return { fetchMock, onStarted };
}

const field = () =>
  screen.getByLabelText<HTMLInputElement>("Claim agents at once");
const button = () =>
  screen.getByRole<HTMLButtonElement>("button", { name: "Start dispatch" });

function choose(value: string) {
  fireEvent.change(field(), { target: { value } });
}

async function press() {
  await act(async () => {
    fireEvent.click(button());
    await Promise.resolve();
  });
}

it("starts with 3 claim agents and takes 1 to 25", () => {
  show();
  expect(field().value).toBe("3");
  expect([field().min, field().max]).toEqual(["1", "25"]);
  for (const value of ["", "0", "26", "2.5"]) {
    choose(value);
    expect(button().disabled).toBe(true);
  }
  for (const value of ["1", "25"]) {
    choose(value);
    expect(button().disabled).toBe(false);
  }
});

it("asks the backend to start a dispatch with the chosen number", async () => {
  const { fetchMock, onStarted } = show();
  choose("7");
  await press();
  expect(fetchMock).toHaveBeenCalledExactlyOnceWith("/api/dispatches", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ agents: 7 }),
  });
  expect(onStarted).toHaveBeenCalledOnce();
  expect(screen.queryByRole("alert")).toBeNull();
});

it.each([
  [409, "A dispatch or an evaluation is already running."],
  [503, "The agent's service isn't running."],
])("shows why a start was refused with a %i", async (status, detail) => {
  const { onStarted } = show(() => Response.json({ detail }, { status }));
  await press();
  expect((await screen.findByRole("alert")).textContent).toBe(detail);
  expect(onStarted).not.toHaveBeenCalled();
  expect(button().disabled).toBe(false);
});

it("says what failed when the backend gives no reason", async () => {
  show(() => new Response("", { status: 500 }));
  await press();
  expect((await screen.findByRole("alert")).textContent).toBe(
    "/api/dispatches gave 500",
  );
});
