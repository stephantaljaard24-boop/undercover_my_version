import { useSyncExternalStore } from "react";

export type Route =
  | { page: "queue" }
  | { page: "claim"; claimId: string }
  | { page: "configuration"; version: number | null }
  | { page: "settings" }
  | { page: "improvement" }
  | { page: "scoreboard" }
  | { page: "evaluation"; runId: string };

export function routeOf(hash: string): Route {
  const claim = /^#\/claims\/([^/]+)$/.exec(hash);
  if (claim?.[1])
    return { page: "claim", claimId: decodeURIComponent(claim[1]) };
  const evaluation = /^#\/evaluations\/([^/]+)$/.exec(hash);
  if (evaluation?.[1])
    return { page: "evaluation", runId: decodeURIComponent(evaluation[1]) };
  const configuration = /^#\/configuration(?:\/(\d+))?$/.exec(hash);
  if (configuration) {
    // The version is left out of the address of the page as a whole.
    const version = configuration[1] ? Number(configuration[1]) : null;
    return { page: "configuration", version };
  }
  if (hash === "#/settings") return { page: "settings" };
  if (hash === "#/improvement") return { page: "improvement" };
  if (hash === "#/scoreboard") return { page: "scoreboard" };
  return { page: "queue" };
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}

export function useRoute(): Route {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  return routeOf(hash);
}
