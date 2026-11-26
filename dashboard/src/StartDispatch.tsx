import { useState } from "react";
import type { SyntheticEvent } from "react";
import { AgentsField } from "./AgentsField";
import { DEFAULT_AGENTS, isAgentCount, startDispatch } from "./runs";

/** Start a dispatch of the queue, and say why if it is refused. */
export function StartDispatch({
  onStarted,
}: Readonly<{ onStarted: () => void }>) {
  const [agents, setAgents] = useState(String(DEFAULT_AGENTS));
  const [starting, setStarting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  function start(event: SyntheticEvent) {
    event.preventDefault();
    setStarting(true);
    setProblem(null);
    startDispatch(Number(agents))
      .then(onStarted)
      .catch((error: unknown) => {
        setProblem(error instanceof Error ? error.message : String(error));
      })
      .finally(() => {
        setStarting(false);
      });
  }

  return (
    <form
      className="panel card start"
      aria-label="Start a dispatch"
      onSubmit={start}
    >
      <AgentsField value={agents} onChange={setAgents} />
      <button
        className="button"
        type="submit"
        disabled={starting || !isAgentCount(agents)}
      >
        Start dispatch
      </button>
      {problem && (
        <p className="error" role="alert">
          {problem}
        </p>
      )}
    </form>
  );
}
