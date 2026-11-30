import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Handler } from "./api";
import { App } from "./App";
import { authAnswer, DANA, emailOf, MARCUS, PASSWORD } from "./auth-stand-in";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  window.location.hash = "";
});

function backend(url: string, me: Handler | null): Response {
  if (url === "/api/me")
    return me
      ? Response.json(me)
      : Response.json(
          { detail: "sam@example.com isn't one of the handlers" },
          { status: 403 },
        );
  if (url === "/api/settings") return new Response("", { status: 404 });
  if (url.startsWith("/api/evaluations/"))
    return new Response("", { status: 404 });
  return Response.json(url === "/api/dispatches/current" ? null : []);
}

function stubServices(me: Handler | null = DANA) {
  const fetchMock = vi.fn((url: string, init?: RequestInit) =>
    Promise.resolve(authAnswer(url, init) ?? backend(url, me)),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function signInAs(handler: Handler, password = PASSWORD) {
  fireEvent.change(await screen.findByLabelText("Email"), {
    target: { value: emailOf(handler) },
  });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: password },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

it("shows the sign-in page at every address until a handler signs in", async () => {
  const fetchMock = stubServices();
  window.location.hash = "#/scoreboard";
  render(<App />);
  expect(await screen.findByRole("form", { name: "Sign in" })).toBeDefined();
  expect(screen.queryByRole("link", { name: "Queue" })).toBeNull();
  expect(fetchMock).not.toHaveBeenCalled();
});

it("says so when the password is wrong", async () => {
  stubServices();
  render(<App />);
  await signInAs(DANA, "not-the-password");
  expect(
    await screen.findByText("The email or password is wrong."),
  ).toBeDefined();
  expect(screen.getByRole("form", { name: "Sign in" })).toBeDefined();
});

it("signs a handler in, names them, and signs them out", async () => {
  const fetchMock = stubServices();
  render(<App />);
  await signInAs(DANA);
  expect(await screen.findByText("Claims queue")).toBeDefined();
  expect(screen.getByText("Dana Whitfield")).toBeDefined();
  expect(screen.getByText("Senior Claims Handler")).toBeDefined();
  const asked = fetchMock.mock.calls.find(([url]) => url === "/api/me");
  expect(asked?.[1]?.headers).toEqual({
    Authorization: "Bearer token-of-dana.whitfield@undercover.example",
  });

  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("form", { name: "Sign in" })).toBeDefined();
});

it("marks where the handler is as they move between pages", async () => {
  stubServices(MARCUS);
  render(<App />);
  await signInAs(MARCUS);
  await screen.findByText("Claims queue");
  const current = () =>
    screen
      .getAllByRole("link")
      .filter((link) => link.getAttribute("aria-current") === "page")
      .map((link) => link.textContent);
  expect(current()).toEqual(["Queue"]);
  const visit = (hash: string) => {
    act(() => {
      window.location.hash = hash;
    });
  };
  visit("#/configuration");
  expect(
    await screen.findByRole("heading", { name: "Configuration" }),
  ).toBeDefined();
  expect(current()).toEqual(["Configuration"]);
  visit("#/settings");
  expect(
    await screen.findByRole("heading", { name: "Settings" }),
  ).toBeDefined();
  expect(current()).toEqual(["Settings"]);
  visit("#/scoreboard");
  expect(
    await screen.findByText("No evaluations yet. Start one above."),
  ).toBeDefined();
  visit("#/evaluations/evaluation-1a2b3c4d");
  expect(
    await screen.findByText("The evaluation could not be loaded."),
  ).toBeDefined();
  expect(current()).toEqual(["Scoreboard"]);
  visit("#/claims/CLM-1001");
  expect(
    await screen.findByText("The claim could not be loaded."),
  ).toBeDefined();
  expect(current()).toEqual(["Queue"]);
});

it("says why when the signed-in person is no handler, and lets them leave", async () => {
  stubServices(null);
  render(<App />);
  await signInAs(DANA);
  expect(
    await screen.findByText("sam@example.com isn't one of the handlers"),
  ).toBeDefined();
  expect(screen.queryByText("Claims queue")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("form", { name: "Sign in" })).toBeDefined();
});
