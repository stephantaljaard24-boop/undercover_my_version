import { useState } from "react";
import type { ReactNode, SyntheticEvent } from "react";
import { AgentsField } from "./AgentsField";
import { DEFAULT_AGENTS, isAgentCount } from "./runs";

/**
 * A form that starts a run with a chosen number of claim agents, and says why if
 * it is refused. `children` are the fields a run needs besides that number.
 */
export function StartForm({
  title,
  action,
  start,
  onStarted,
  children,
}: Readonly<{
  title: string;
  action: string;
  start: (agents: number) => Promise<void>;
  onStarted: () => void;
  children?: ReactNode;
}>) {
  const [agents, setAgents] = useState(String(DEFAULT_AGENTS));
  const [starting, setStarting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  function submit(event: SyntheticEvent) {
    event.preventDefault();
    setStarting(true);
    setProblem(null);
    start(Number(agents))
      .then(onStarted)
      .catch((error: unknown) => {
        setProblem(error instanceof Error ? error.message : String(error));
      })
      .finally(() => {
        setStarting(false);
      });
  }

  return (
    <form className="panel card start" aria-label={title} onSubmit={submit}>
      {children}
      <AgentsField value={agents} onChange={setAgents} />
      <button
        className="button"
        type="submit"
        disabled={starting || !isAgentCount(agents)}
      >
        {action}
      </button>
      {problem && (
        <p className="error" role="alert">
          {problem}
        </p>
      )}
    </form>
  );
}
