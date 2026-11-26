import type { ClaimDetail, SignOff } from "./api";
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
  /** True for an evaluation's copy, which nobody signs off. */
  copy: boolean;
  onSignedOff: () => void;
}

function PaymentLine({ claim, copy, onSignedOff }: Readonly<Props>) {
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
          Payment blocked: waiting for a handler&apos;s sign-off.
        </p>
        <SignOffPanel claimId={claim.claim_id} onSignedOff={onSignedOff} />
      </>
    );
  return (
    <>
      <p>Not paid yet.</p>
      {signedOff}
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
          <p className="muted small">
            Policy section: {decision.policy_section}
          </p>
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
