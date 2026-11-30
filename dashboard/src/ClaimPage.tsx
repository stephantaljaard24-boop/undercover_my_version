import { useCallback } from "react";
import { fetchClaimView } from "./api";
import type {
  ClaimDetail,
  ClaimView,
  Customer,
  Policy,
  SectionRead,
  Step,
} from "./api";
import { DecisionPanel } from "./DecisionPanel";
import {
  DOCUMENT_LABELS,
  formatDate,
  formatType,
  STATUS_LABELS,
  STATUS_TONES,
} from "./labels";
import { LoadState } from "./LoadState";
import { formatCents } from "./money";
import { PageHeader } from "./PageHeader";
import { fetchClaimEvaluation } from "./runs";
import { StatusPill } from "./StatusPill";
import { usePolling } from "./usePolling";

const WORKING_POLL_MS = 2000;
// A signed-off claim is about to be paid, which a handler is waiting to see.
const PAYING_POLL_MS = 1000;
const WAITING_POLL_MS = 3000;

const STEP_LABELS: Record<Step["kind"], string> = {
  tool_call: "Tool call",
  tool_result: "Tool result",
  reply: "Reply",
  error: "Error",
};

/** A claim's page, with the evaluation it is a copy for, if it is one. */
type Page = ClaimView & { evaluationId: string | null };

/**
 * Keep watching a claim until it is decided or left for a handler. The agent
 * pays an approval after it records the decision, and after a sign-off. A copy
 * held for a sign-off stays as it is.
 */
function pollDelay({ claim, evaluationId }: Page): number | null {
  if (claim.status === "decided" || claim.status === "needs_handler")
    return null;
  if (claim.status === "awaiting_sign_off" && evaluationId) return null;
  if (claim.status !== "in_progress") return WAITING_POLL_MS;
  return claim.sign_off ? PAYING_POLL_MS : WORKING_POLL_MS;
}

function BackLink({ evaluationId }: Readonly<{ evaluationId: string | null }>) {
  if (evaluationId === null)
    return (
      <p>
        <a href="#/">Back to the queue</a>
      </p>
    );
  return (
    <p>
      <a href={`#/evaluations/${evaluationId}`}>Back to the evaluation</a>
      <span className="muted"> This is its copy of a claim.</span>
    </p>
  );
}

function PolicyPanel({ policy }: Readonly<{ policy: Policy }>) {
  return (
    <section className="panel card">
      <h2>Policy</h2>
      <dl>
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Plan</dt>
        <dd>{formatType(policy.plan)}</dd>
        <dt>Add-ons</dt>
        <dd>
          {policy.add_ons.length > 0
            ? policy.add_ons.map(formatType).join(", ")
            : "None"}
        </dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination}, {formatDate(policy.trip.departs_on)} to{" "}
          {formatDate(policy.trip.returns_on)}
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{formatCents(policy.trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
      </dl>
    </section>
  );
}

function CustomerPanel({ customer }: Readonly<{ customer: Customer }>) {
  return (
    <section className="panel card">
      <h2>Customer</h2>
      <p>
        {customer.name}{" "}
        <span className="muted small">
          since {formatDate(customer.customer_since)}
        </span>
      </p>
      <h3>Earlier claims</h3>
      {customer.previous_claims.length === 0 ? (
        <p className="muted">None.</p>
      ) : (
        <ul>
          {customer.previous_claims.map((earlier) => (
            <li key={earlier.claim_id}>
              <span className="mono">{earlier.claim_id}</span>{" "}
              {formatDate(earlier.filed_on)}: {earlier.summary},{" "}
              {earlier.outcome}
              {earlier.amount_paid > 0 && (
                <>, paid {formatCents(earlier.amount_paid)}</>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** A step's text, with what the model put between double asterisks in bold. */
function Emphasized({ text }: Readonly<{ text: string }>) {
  // Every second part was between asterisks.
  const parts = text.split(/\*\*(.+?)\*\*/).map((words, id) => ({ words, id }));
  return parts.map(({ words, id }) =>
    id % 2 ? <strong key={id}>{words}</strong> : words,
  );
}

function StepsPanel({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel card">
      <h2>What the agent did</h2>
      {steps.length === 0 ? (
        <p className="muted">Nothing yet.</p>
      ) : (
        <ol className="steps">
          {steps.map((step) => (
            <li key={step.id} className={`step-${step.kind}`}>
              <span className="step-kind">{STEP_LABELS[step.kind]}</span>
              <pre>
                <Emphasized text={step.text} />
              </pre>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function ReadsPanel({ reads }: Readonly<{ reads: SectionRead[] }>) {
  return (
    <section className="panel card">
      <h2>What the agent read</h2>
      {reads.length === 0 ? (
        <p className="muted">Nothing read yet.</p>
      ) : (
        <ul className="reads">
          {reads.map((read) => (
            <li key={`${read.document}-${read.section}`}>
              {DOCUMENT_LABELS[read.document]}, section {read.section}:{" "}
              {read.title}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ClaimPanel({ claim }: Readonly<{ claim: ClaimDetail }>) {
  return (
    <section className="panel card">
      <h2>Claim</h2>
      <p className="muted small">
        {formatType(claim.claim_type)}, submitted{" "}
        {formatDate(claim.submitted_on)}. Incident on{" "}
        {formatDate(claim.incident_date)} in {claim.incident_location}.
      </p>
      <p>{claim.story}</p>
      <h3>Items claimed</h3>
      <table className="items">
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td className="amount mono">{formatCents(item.amount)}</td>
            </tr>
          ))}
          <tr className="total">
            <td>Total claimed</td>
            <td className="amount mono">{formatCents(claim.amount_claimed)}</td>
          </tr>
        </tbody>
      </table>
      <h3>Documents</h3>
      {claim.documents.map((document) => (
        <article key={document.name} className="document">
          <h4>
            {document.name}{" "}
            <span className="muted small">{formatType(document.type)}</span>
          </h4>
          <p>{document.content}</p>
        </article>
      ))}
    </section>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const load = useCallback(async (): Promise<Page> => {
    const [view, evaluationId] = await Promise.all([
      fetchClaimView(claimId),
      fetchClaimEvaluation(claimId),
    ]);
    return { ...view, evaluationId };
  }, [claimId]);
  const { data, problem, reload } = usePolling(load, pollDelay);

  if (!data) return <LoadState what="the claim" problem={problem} />;

  const { claim, policy, customer, steps, reads, evaluationId } = data;
  return (
    <>
      <BackLink evaluationId={evaluationId} />
      <PageHeader
        title={
          <>
            <span className="mono">{claim.claim_id}</span>{" "}
            <StatusPill tone={STATUS_TONES[claim.status]}>
              {STATUS_LABELS[claim.status]}
            </StatusPill>
          </>
        }
        purpose={claim.summary}
      />
      <div className="columns">
        <ClaimPanel claim={claim} />
        <div className="side">
          <DecisionPanel
            claim={claim}
            copy={evaluationId !== null}
            onSignedOff={reload}
          />
          <ReadsPanel reads={reads} />
        </div>
      </div>
      <div className="columns">
        <PolicyPanel policy={policy} />
        <CustomerPanel customer={customer} />
      </div>
      <StepsPanel steps={steps} />
    </>
  );
}
