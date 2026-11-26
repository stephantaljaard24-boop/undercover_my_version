import { useCallback } from "react";
import { ClaimLink } from "./ClaimLink";
import { DecisionBadge } from "./DecisionBadge";
import {
  formatCost,
  formatDateTime,
  formatDuration,
  MEASURES,
  RUN_STATUS_LABELS,
  setTitle,
} from "./labels";
import { fetchEvaluation } from "./runs";
import type { EvaluationClaim, EvaluationDetail } from "./runs";
import { Total } from "./Total";
import { usePolling } from "./usePolling";

const WORKING_POLL_MS = 3000;

/** Keep watching an evaluation while it runs. */
function pollDelay({ status }: EvaluationDetail): number | null {
  return status === "running" ? WORKING_POLL_MS : null;
}

function ClaimRow({ claim }: Readonly<{ claim: EvaluationClaim }>) {
  return (
    <tr className={claim.miss ? "miss" : undefined}>
      <td className="nowrap">
        <ClaimLink claimId={claim.claim_id} />
        <div className="muted small">
          Copy of <span className="mono">{claim.original_id}</span>
        </div>
      </td>
      <td>{claim.miss && <span className="pill miss-pill">Miss</span>}</td>
      <td>
        <DecisionBadge
          decision={claim.handler_decision}
          payout={claim.handler_payout}
        />
      </td>
      <td>
        {claim.decision ? (
          <DecisionBadge decision={claim.decision} payout={claim.payout} />
        ) : (
          <span className="muted">Not decided</span>
        )}
      </td>
      <td>{claim.explanation}</td>
      <td className="amount mono">{formatDuration(claim.milliseconds)}</td>
      <td className="amount mono">{formatCost(claim.cost)}</td>
    </tr>
  );
}

function Results({ evaluation }: Readonly<{ evaluation: EvaluationDetail }>) {
  const { measures, claims } = evaluation;
  const misses = claims.filter((claim) => claim.miss).length;
  return (
    <>
      <section className="panel card run" aria-label="Measures">
        {measures ? (
          <dl className="totals">
            {MEASURES.map((measure) => (
              <Total
                key={measure.label}
                label={measure.label}
                value={measure.value(measures)}
              />
            ))}
          </dl>
        ) : (
          <p className="muted">The measures appear when the evaluation ends.</p>
        )}
      </section>
      <p>
        Misses: {misses} of {claims.length}. A miss is a different decision, or
        a payout more than $1.00 from the handler&apos;s.
      </p>
      <div className="scroll">
        <table className="panel queue results" aria-label="Claims evaluated">
          <thead>
            <tr>
              <th>Claim</th>
              <th aria-label="Miss"></th>
              <th>Handler</th>
              <th>Agent</th>
              <th>Agent&apos;s reason</th>
              <th className="amount">Time</th>
              <th className="amount">Cost</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <ClaimRow key={claim.claim_id} claim={claim} />
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function EvaluationPage({ runId }: Readonly<{ runId: string }>) {
  const load = useCallback(() => fetchEvaluation(runId), [runId]);
  const { data, failed } = usePolling(load, pollDelay);

  if (!data) {
    return (
      <p className="muted">
        {failed
          ? "The evaluation could not be loaded."
          : "Loading the evaluation."}
      </p>
    );
  }

  return (
    <>
      <p>
        <a href="#/scoreboard">Back to the scoreboard</a>
      </p>
      <h1>
        {setTitle(data)}{" "}
        <span className={`pill run-${data.status}`}>
          {RUN_STATUS_LABELS[data.status]}
        </span>
      </h1>
      <p className="muted">
        Started {formatDateTime(data.started_at)}. Claim agents at once:{" "}
        {data.agents}. Model: {data.model}, reasoning effort {data.effort}.
      </p>
      <Results evaluation={data} />
    </>
  );
}
