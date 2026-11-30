import { useCallback } from "react";
import { ClaimLink } from "./ClaimLink";
import { DecisionBadge } from "./DecisionBadge";
import {
  formatCost,
  formatDateTime,
  formatDuration,
  MEASURES,
  RUN_STATUS_LABELS,
  RUN_STATUS_TONES,
  setTitle,
} from "./labels";
import { LoadState } from "./LoadState";
import { PageHeader } from "./PageHeader";
import { fetchEvaluation } from "./runs";
import type { ClaimGrade, EvaluationClaim, EvaluationDetail } from "./runs";
import { StatusPill } from "./StatusPill";
import { Total } from "./Total";
import { usePolling } from "./usePolling";

const WORKING_POLL_MS = 3000;

/** Keep watching an evaluation while it runs. */
function pollDelay({ status }: EvaluationDetail): number | null {
  return status === "running" ? WORKING_POLL_MS : null;
}

function yesOrNo(check: boolean): string {
  return check ? "Yes" : "No";
}

/** The judge's grade and its two checks, or that there is none once ended. */
function GradeCells({
  grade,
  ended,
}: Readonly<{ grade: ClaimGrade | null; ended: boolean }>) {
  if (grade === null)
    return (
      <>
        <td className="amount muted">{ended && "Not graded"}</td>
        <td />
        <td />
      </>
    );
  return (
    <>
      <td className="amount mono">
        {grade.letter} {grade.grade}
      </td>
      <td>{yesOrNo(grade.same_grounds)}</td>
      <td>{yesOrNo(grade.same_section)}</td>
    </>
  );
}

function ClaimRow({
  claim,
  ended,
}: Readonly<{ claim: EvaluationClaim; ended: boolean }>) {
  return (
    <tr className={claim.miss ? "miss" : undefined}>
      <td className="nowrap">
        <ClaimLink claimId={claim.claim_id} />
        <div className="muted small">
          Copy of <span className="mono">{claim.original_id}</span>
        </div>
        {claim.miss && <StatusPill tone="raspberry">Miss</StatusPill>}
      </td>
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
      <td className="reason">{claim.explanation}</td>
      <GradeCells grade={claim.grade} ended={ended} />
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
          <dl className="totals measures">
            {MEASURES.map((measure) => (
              <Total
                key={measure.label}
                label={measure.label}
                value={measure.value(measures)}
              />
            ))}
            <Total
              label="Judge's cost"
              value={formatCost(evaluation.judge_cost)}
            />
          </dl>
        ) : (
          <p className="muted">The measures appear when the evaluation ends.</p>
        )}
      </section>
      <p>
        Misses: {misses} of {claims.length}. A miss is a different decision, or
        a payout more than $1.00 from the handler&apos;s.
      </p>
      <p className="muted small">
        Decision accuracy counts the right decision. Accuracy also needs the
        payout within $1.00. A grade is the judge&apos;s letter, F to A, with
        its score from 0 to 3.
      </p>
      <div className="scroll">
        <table className="panel queue results" aria-label="Claims evaluated">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Handler</th>
              <th>Agent</th>
              <th>Agent&apos;s reason</th>
              <th className="amount">Grade, of 3</th>
              <th>Same grounds</th>
              <th>Same section</th>
              <th className="amount">Time</th>
              <th className="amount">Cost</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <ClaimRow
                key={claim.claim_id}
                claim={claim}
                ended={evaluation.status !== "running"}
              />
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function EvaluationPage({ runId }: Readonly<{ runId: string }>) {
  const load = useCallback(() => fetchEvaluation(runId), [runId]);
  const { data, problem } = usePolling(load, pollDelay);

  if (!data) return <LoadState what="the evaluation" problem={problem} />;

  return (
    <>
      <p>
        <a href="#/scoreboard">Back to the scoreboard</a>
      </p>
      <PageHeader
        title={
          <>
            {setTitle(data)}{" "}
            <StatusPill tone={RUN_STATUS_TONES[data.status]}>
              {RUN_STATUS_LABELS[data.status]}
            </StatusPill>
          </>
        }
        purpose={
          <>
            Started {formatDateTime(data.started_at)}. Claim agents at once:{" "}
            {data.agents}. Version {data.version}, model{" "}
            <span className="mono">{data.model}</span>, reasoning effort{" "}
            {data.effort}.
          </>
        }
      />
      <Results evaluation={data} />
    </>
  );
}
