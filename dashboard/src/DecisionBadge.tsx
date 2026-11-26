import type { Verdict } from "./api";
import { VERDICT_LABELS } from "./labels";
import { formatCents } from "./money";

/** A decision, with the payout of an approval. Nothing before there is one. */
export function DecisionBadge({
  decision,
  payout,
}: Readonly<{ decision: Verdict | null; payout: number | null }>) {
  if (decision === null) return null;
  return (
    <>
      <span className={`pill decision-${decision}`}>
        {VERDICT_LABELS[decision]}
      </span>
      {decision === "approve" && payout !== null && (
        <>
          {" "}
          <span className="mono payout">{formatCents(payout)}</span>
        </>
      )}
    </>
  );
}
