import { DecisionBadge } from "./DecisionBadge";
import {
  formatCost,
  formatDuration,
  formatTime,
  RUN_STATUS_LABELS,
  STATUS_LABELS,
} from "./labels";
import { formatCents } from "./money";
import type { Dispatch, RunClaim, Summary } from "./runs";

function ClaimLink({ claimId }: Readonly<{ claimId: string }>) {
  return (
    <a className="mono" href={`#/claims/${claimId}`}>
      {claimId}
    </a>
  );
}

function ClaimList({
  title,
  claimIds,
}: Readonly<{ title: string; claimIds: string[] }>) {
  if (claimIds.length === 0) return null;
  return (
    <>
      <h4>{title}</h4>
      <ul className="claim-list">
        {claimIds.map((claimId) => (
          <li key={claimId}>
            <ClaimLink claimId={claimId} />
          </li>
        ))}
      </ul>
    </>
  );
}

function Total({ label, value }: Readonly<{ label: string; value: string }>) {
  return (
    <div>
      <dt>{label}</dt>
      <dd className="mono">{value}</dd>
    </div>
  );
}

function DispatchSummary({ summary }: Readonly<{ summary: Summary }>) {
  return (
    <section className="summary" aria-label="Summary">
      <h3>Summary</h3>
      <p>
        {summary.approved} approved, {summary.declined} declined,{" "}
        {summary.referred} referred.
      </p>
      {summary.awaiting_sign_off.length > 0 && (
        <>
          <h4>Payouts waiting for a sign-off</h4>
          <ul className="claim-list">
            {summary.awaiting_sign_off.map((held) => (
              <li key={held.claim_id}>
                <ClaimLink claimId={held.claim_id} />{" "}
                <span className="mono">{formatCents(held.payout)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      <ClaimList title="Left for a handler" claimIds={summary.needs_handler} />
      <ClaimList title="Still in progress" claimIds={summary.in_progress} />
      <ClaimList title="Still waiting" claimIds={summary.waiting} />
      <p className="muted small">As it stood when the dispatch finished.</p>
    </section>
  );
}

function ClaimRow({ claim }: Readonly<{ claim: RunClaim }>) {
  return (
    <tr>
      <td>
        <ClaimLink claimId={claim.claim_id} />
      </td>
      <td>
        <span className={`pill status-${claim.status}`}>
          {STATUS_LABELS[claim.status]}
        </span>
      </td>
      <td>
        <DecisionBadge decision={claim.decision} payout={claim.payout} />
      </td>
      <td className="nowrap">
        {claim.started_at && formatTime(claim.started_at)}
      </td>
      <td className="amount mono">{formatDuration(claim.milliseconds)}</td>
      <td className="amount mono">{formatCost(claim.cost)}</td>
    </tr>
  );
}

function RunClaims({ claims }: Readonly<{ claims: RunClaim[] }>) {
  return (
    <table className="run-claims" aria-label="Dispatch claims">
      <thead>
        <tr>
          <th>Claim</th>
          <th>Status</th>
          <th>Decision</th>
          <th>Started</th>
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
  );
}

/** The latest dispatch: its claims, what it has cost and, at the end, its summary. */
export function RunPanel({ run }: Readonly<{ run: Dispatch }>) {
  return (
    <section className="panel card run" aria-label="Current dispatch">
      <h2>
        Current dispatch{" "}
        <span className={`pill run-${run.status}`}>
          {RUN_STATUS_LABELS[run.status]}
        </span>
      </h2>
      <p className="muted small">
        Claim agents at once: {run.agents}. Model: {run.model}, reasoning effort{" "}
        {run.effort}.
      </p>
      <dl className="totals">
        <Total label="Model cost" value={formatCost(run.cost)} />
        <Total label="Agent time" value={formatDuration(run.milliseconds)} />
        {run.run_milliseconds !== null && (
          <Total
            label="Run time"
            value={formatDuration(run.run_milliseconds)}
          />
        )}
      </dl>
      {run.summary && <DispatchSummary summary={run.summary} />}
      {run.claims.length > 0 ? (
        <RunClaims claims={run.claims} />
      ) : (
        <p className="muted">No claims in this dispatch.</p>
      )}
    </section>
  );
}
