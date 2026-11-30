import { fetchClaims, STATUSES } from "./api";
import { DecisionBadge } from "./DecisionBadge";
import { formatCents } from "./money";
import { formatDate, formatType, STATUS_LABELS, STATUS_TONES } from "./labels";
import { Empty, LoadState } from "./LoadState";
import { PageHeader } from "./PageHeader";
import { RunPanel } from "./RunPanel";
import { fetchCurrentDispatch } from "./runs";
import { StartDispatch } from "./StartDispatch";
import { StatusPill } from "./StatusPill";
import { usePolling } from "./usePolling";

const QUEUE_POLL_MS = 3000;

function keepPolling(): number {
  return QUEUE_POLL_MS;
}

/** The queue with the latest dispatch. */
async function loadQueue() {
  const [claims, run] = await Promise.all([
    fetchClaims(),
    fetchCurrentDispatch(),
  ]);
  return { claims, run };
}

export function QueuePage() {
  const { data, problem, reload } = usePolling(loadQueue, keepPolling);

  if (!data) return <LoadState what="the queue" problem={problem} />;

  const { claims, run } = data;
  return (
    <>
      <PageHeader
        title="Claims queue"
        purpose="Every claim and where it stands. A dispatch works the claims that wait."
      />
      <StartDispatch onStarted={reload} />
      {run ? (
        <RunPanel run={run} />
      ) : (
        <Empty>
          No dispatch yet. Start one above to work the claims that wait.
        </Empty>
      )}
      <section className="counts" aria-label="Claims by status">
        {STATUSES.map((status) => (
          <div
            key={status}
            className={`panel count tone-${STATUS_TONES[status]}`}
          >
            <span className="number">
              {claims.filter((claim) => claim.status === status).length}
            </span>
            <span>{STATUS_LABELS[status]}</span>
          </div>
        ))}
      </section>
      <table className="panel queue claims" aria-label="All claims">
        <thead>
          <tr>
            <th>Claim</th>
            <th>Customer</th>
            <th>Summary</th>
            <th>Submitted</th>
            <th className="amount">Claimed</th>
            <th>Status</th>
            <th>Decision and payout</th>
          </tr>
        </thead>
        <tbody>
          {claims.map((claim) => (
            <tr key={claim.claim_id}>
              <td>
                <a
                  className="mono stretched"
                  href={`#/claims/${claim.claim_id}`}
                >
                  {claim.claim_id}
                </a>
                <div className="muted small">
                  {formatType(claim.claim_type)}
                </div>
              </td>
              <td>{claim.customer_name}</td>
              <td>{claim.summary}</td>
              <td className="nowrap">{formatDate(claim.submitted_on)}</td>
              <td className="amount mono">
                {formatCents(claim.amount_claimed)}
              </td>
              <td>
                <StatusPill tone={STATUS_TONES[claim.status]}>
                  {STATUS_LABELS[claim.status]}
                </StatusPill>
              </td>
              <td>
                <DecisionBadge
                  decision={claim.decision}
                  payout={claim.payout}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
