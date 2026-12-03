import { afterEach, expect, it, vi } from "vitest";
import { authAnswer, DANA, emailOf, PASSWORD } from "./auth-stand-in";
import { get, post, put } from "./http";
import { accessToken, signIn, signOut } from "./session";

const sources = import.meta.glob<string>(
  ["./**/*.{ts,tsx}", "!./**/*.test.*"],
  {
    query: "?raw",
    import: "default",
    eager: true,
  },
);

afterEach(() => {
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

function stubServices() {
  const fetchMock = vi.fn((url: string, init?: RequestInit) =>
    Promise.resolve(authAnswer(url, init) ?? Response.json({})),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

it("sends the signed-in handler's token with each action", async () => {
  const fetchMock = stubServices();
  await signIn(emailOf(DANA), PASSWORD);
  const token = `token-of-${emailOf(DANA)}`;
  expect(await accessToken()).toBe(token);

  await post("/api/claims/CLM-1001/sign-off");
  await post("/api/dispatches", { agents: 3 });
  const sent = fetchMock.mock.calls.filter(([url]) => url.startsWith("/api/"));
  expect(sent.map(([, init]) => init?.headers)).toEqual([
    { Authorization: `Bearer ${token}` },
    { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
  ]);
});

it("sends the signed-in handler's token with each read", async () => {
  const fetchMock = stubServices();
  await signIn(emailOf(DANA), PASSWORD);
  await get("/api/claims");
  await get("/api/me");
  await put("/api/settings", { approval_limit: "1000.00" });
  const sent = fetchMock.mock.calls.filter(([url]) => url.startsWith("/api/"));
  const bearer = `Bearer token-of-${emailOf(DANA)}`;
  expect(sent.map(([, init]) => init?.headers)).toEqual([
    { Authorization: bearer },
    { Authorization: bearer },
    { Authorization: bearer, "Content-Type": "application/json" },
  ]);
});

it("sends no token once the handler signs out", async () => {
  const fetchMock = stubServices();
  await signIn(emailOf(DANA), PASSWORD);
  await signOut();
  expect(await accessToken()).toBeNull();
  await post("/api/dispatches", { agents: 3 });
  expect(fetchMock.mock.calls.at(-1)?.[1]?.headers).toEqual({
    "Content-Type": "application/json",
  });
});

it("is the only module that knows Supabase", () => {
  const importers = Object.entries(sources)
    .filter(([, source]) => source.includes('from "@supabase/'))
    .map(([path]) => path);
  expect(importers).toEqual(["./session.ts"]);
});
