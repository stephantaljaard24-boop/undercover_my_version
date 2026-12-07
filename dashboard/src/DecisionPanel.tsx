import type { Calculation, ClaimDetail, SignOff, Step } from "./api";
import { DecisionBadge } from "./DecisionBadge";
import { formatDateTime } from "./labels";
import { formatCents } from "./money";
import { SignOffPanel } from "./SignOffPanel";

function SignedOffLine({ signOff }: Readonly<{ signOff: SignOff }>) {
  return (
    <p className="muted small">
      Signed off by {signOff.signed_off_by} on{" "}
      {formatDateTime(signOff.signed_off_at)}.
    </p>
  );
}

interface Props {
  claim: ClaimDetail;
  /** What the agent did, which says who held a payment back. */
  steps: Step[];
  /** True for an evaluation's copy, which nobody signs off. */
  copy: boolean;
  onSignedOff: () => void;
}

/** True if the Gateway refused to let the agent pay, which is why it is held. */
function heldByGateway(steps: Step[]): boolean {
  return steps.some(
    (step) => step.kind === "refusal" && step.refused_by === "gateway",
  );
}

function PaymentLine({ claim, steps, copy, onSignedOff }: Readonly<Props>) {
  if (claim.decision?.decision !== "approve") return null;
  const signedOff = claim.sign_off && (
    <SignedOffLine signOff={claim.sign_off} />
  );
  if (claim.payment)
    return (
      <>
        <p>Paid {formatCents(claim.payment.amount)}.</p>
        {signedOff}
      </>
    );
  if (claim.status === "awaiting_sign_off" && copy)
    return (
      <p className="muted">
        Held for a sign-off. A copy is never signed off or paid.
      </p>
    );
  if (claim.status === "awaiting_sign_off")
    return (
      <>
        <p className="blocked">
          {heldByGateway(steps)
            ? "Payment blocked: the Gateway refused it, so it waits for a handler's sign-off."
            : "Payment blocked: waiting for a handler's sign-off."}
        </p>
        <SignOffPanel claimId={claim.claim_id} onSignedOff={onSignedOff} />
      </>
    );
  return <p>Not paid yet.</p>;
}

/** How the payout was worked out, line by line. */
function CalculationTable({
  calculation,
}: Readonly<{ calculation: Calculation }>) {
  return (
    <>
      <h3>How the payout was worked out</h3>
      <table className="items">
        <tbody>
          {calculation.lines.map((line) => (
            <tr key={line.step}>
              <td>{line.step}</td>
              <td className="amount mono">{formatCents(line.amount)}</td>
            </tr>
          ))}
          <tr className="total">
            <td>Payout</td>
            <td className="amount mono">{formatCents(calculation.payout)}</td>
          </tr>
        </tbody>
      </table>
    </>
  );
}

/** The agent's decision on a claim, and where its payment stands. */
export function DecisionPanel(props: Readonly<Props>) {
  const { claim } = props;
  const { decision } = claim;
  return (
    <section className="panel card">
      <h2>Decision</h2>
      {decision ? (
        <>
          <p>
            <DecisionBadge
              decision={decision.decision}
              payout={decision.payout}
            />
          </p>
          <p>{decision.explanation}</p>
          {decision.calculation && (
            <CalculationTable calculation={decision.calculation} />
          )}
          <dl className="record">
            <dt>Policy section</dt>
            <dd>{decision.policy_section}</dd>
            <dt>Decided by</dt>
            <dd>{decision.decided_by}</dd>
            <dt>Decided on</dt>
            <dd>{formatDateTime(decision.decided_at)}</dd>
            <dt>Claims manual</dt>
            <dd>Version {decision.manual_version}</dd>
          </dl>
          <PaymentLine {...props} />
        </>
      ) : (
        <p className="muted">
          {claim.status === "in_progress"
            ? "The agent is working on this claim."
            : "No decision yet."}
        </p>
      )}
    </section>
  );
}
