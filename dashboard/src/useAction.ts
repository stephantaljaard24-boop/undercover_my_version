import { useState } from "react";
import { reasonOf } from "./http";

/**
 * Do what a button asks for: say while it is under way, and keep the reason if
 * it is refused.
 */
export function useAction(): {
  busy: boolean;
  problem: string | null;
  run: (act: () => Promise<unknown>) => void;
} {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  function run(act: () => Promise<unknown>) {
    setBusy(true);
    setProblem(null);
    act()
      .catch((error: unknown) => {
        setProblem(reasonOf(error));
      })
      .finally(() => {
        setBusy(false);
      });
  }

  return { busy, problem, run };
}
