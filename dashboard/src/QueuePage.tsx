import { fetchClaims, STATUSES } from "./api";
import { DecisionBadge } from "./DecisionBadge";
import { formatCents } from "./money";
import { formatDate, formatType, STATUS_LABELS } from "./labels";
import { RunPanel } from "./RunPanel";
import { fetchCurrentDispatch } from "./runs";
import { StartDispatch } from "./StartDispatch";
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
  const { data, failed, reload } = usePolling(loadQueue, keepPolling);

  if (!data) {
    return (
      <p className="muted">
        {failed ? "The queue could not be loaded." : "Loading the queue."}
      </p>
    );
  }

  const { claims, run } = data;
  return (
    <>
      <h1>Claims queue</h1>
      <StartDispatch onStarted={reload} />
      {run && <RunPanel run={run} />}
      <section className="counts" aria-label="Claims by status">
        {STATUSES.map((status) => (
          <div key={status} className={`panel count status-${status}`}>
            <span className="number">
              {claims.filter((claim) => claim.status === status).length}
            </span>
            <span>{STATUS_LABELS[status]}</span>
          </div>
        ))}
      </section>
      <table className="panel queue" aria-label="All claims">
        <thead>
          <tr>
            <th>Claim</th>
            <th>Customer</th>
            <th>Summary</th>
            <th>Submitted</th>
            <th className="amount">Claimed</th>
            <th>Status</th>
            <th>Decision</th>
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
                <span className={`pill status-${claim.status}`}>
                  {STATUS_LABELS[claim.status]}
                </span>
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
