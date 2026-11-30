import { expect, it } from "vitest";
import { routeOf } from "./route";

it("finds the page for a hash", () => {
  expect(routeOf("")).toEqual({ page: "queue" });
  expect(routeOf("#/")).toEqual({ page: "queue" });
  expect(routeOf("#/claims/CLM-1001")).toEqual({
    page: "claim",
    claimId: "CLM-1001",
  });
  expect(routeOf("#/configuration")).toEqual({
    page: "configuration",
    version: null,
  });
  expect(routeOf("#/configuration/2")).toEqual({
    page: "configuration",
    version: 2,
  });
  expect(routeOf("#/settings")).toEqual({ page: "settings" });
  expect(routeOf("#/improvement")).toEqual({ page: "improvement" });
  expect(routeOf("#/scoreboard")).toEqual({ page: "scoreboard" });
  expect(routeOf("#/evaluations/evaluation-1a2b3c4d")).toEqual({
    page: "evaluation",
    runId: "evaluation-1a2b3c4d",
  });
  expect(routeOf("#/nowhere")).toEqual({ page: "queue" });
});
