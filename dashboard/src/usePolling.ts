import { useCallback, useEffect, useState } from "react";
import { reasonOf } from "./http";

const RETRY_MS = 3000;

/**
 * Load data, then load it again after the delay that `delay` gives for the
 * latest data. A null delay stops. A failed load is tried again. `reload`
 * loads now and starts the polling again.
 */
export function usePolling<T>(
  load: () => Promise<T>,
  delay: (data: T) => number | null,
): { data: T | null; problem: string | null; reload: () => void } {
  const [data, setData] = useState<T | null>(null);
  // Why the latest load failed, or null if it worked.
  const [problem, setProblem] = useState<string | null>(null);
  const [reloads, setReloads] = useState(0);
  const reload = useCallback(() => {
    setReloads((count) => count + 1);
  }, []);

  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;
    const tick = () => {
      load()
        .then((value) => {
          if (stopped) return;
          setData(value);
          setProblem(null);
          const next = delay(value);
          if (next !== null) timer = window.setTimeout(tick, next);
        })
        .catch((error: unknown) => {
          if (stopped) return;
          setProblem(reasonOf(error));
          timer = window.setTimeout(tick, RETRY_MS);
        });
    };
    tick();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [load, delay, reloads]);

  return { data, problem, reload };
}
