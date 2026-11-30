import {
  formatDateTime,
  MEASURES,
  RUN_STATUS_LABELS,
  RUN_STATUS_TONES,
  setTitle,
} from "./labels";
import { Empty, LoadState } from "./LoadState";
import { PageHeader } from "./PageHeader";
import { fetchEvaluations } from "./runs";
import type { Evaluation } from "./runs";
import { StartEvaluation } from "./StartEvaluation";
import { StatusPill } from "./StatusPill";
import { usePolling } from "./usePolling";

const SCOREBOARD_POLL_MS = 3000;

function keepPolling(): number {
  return SCOREBOARD_POLL_MS;
}

function EvaluationRow({ evaluation }: Readonly<{ evaluation: Evaluation }>) {
  const { measures } = evaluation;
  return (
    <tr>
      <td>
        <a className="stretched" href={`#/evaluations/${evaluation.run_id}`}>
          {setTitle(evaluation)}
        </a>
        <div className="muted small">
          {formatDateTime(evaluation.started_at)}
        </div>
        <div className="muted small">
          Claims: {evaluation.claim_count}. Agents at once: {evaluation.agents}.
        </div>
        <div className="muted small">
          Version {evaluation.version}:{" "}
          <span className="mono">{evaluation.model}</span>, effort{" "}
          {evaluation.effort}
        </div>
      </td>
      <td>
        <StatusPill tone={RUN_STATUS_TONES[evaluation.status]}>
          {RUN_STATUS_LABELS[evaluation.status]}
        </StatusPill>
      </td>
      {MEASURES.map((measure) => (
        <td key={measure.label} className="amount mono">
          {measures && measure.value(measures)}
        </td>
      ))}
    </tr>
  );
}

function Evaluations({ evaluations }: Readonly<{ evaluations: Evaluation[] }>) {
  if (evaluations.length === 0)
    return <Empty>No evaluations yet. Start one above.</Empty>;
  return (
    <div className="scroll">
      <table className="panel queue scoreboard" aria-label="Evaluations">
        <thead>
          <tr>
            <th>Evaluation</th>
            <th>Status</th>
            {MEASURES.map((measure) => (
              <th key={measure.label} className="amount">
                {measure.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {evaluations.map((evaluation) => (
            <EvaluationRow key={evaluation.run_id} evaluation={evaluation} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ScoreboardPage() {
  const { data, problem, reload } = usePolling(fetchEvaluations, keepPolling);

  return (
    <>
      <PageHeader
        title="Scoreboard"
        purpose="How the agent does on claims our handlers have decided. An evaluation works its own copies, so the queue stays as it is."
      />
      <StartEvaluation onStarted={reload} />
      {data === null ? (
        <LoadState what="the evaluations" problem={problem} />
      ) : (
        <Evaluations evaluations={data} />
      )}
    </>
  );
}
