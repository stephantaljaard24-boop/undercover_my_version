import type { Verdict } from "./api";
import { VERDICT_LABELS, VERDICT_TONES } from "./labels";
import { formatCents } from "./money";
import { StatusPill } from "./StatusPill";

/** A decision, with the payout of an approval. Nothing before there is one. */
export function DecisionBadge({
  decision,
  payout,
}: Readonly<{ decision: Verdict | null; payout: number | null }>) {
  if (decision === null) return null;
  return (
    <span className="decision">
      <StatusPill tone={VERDICT_TONES[decision]}>
        {VERDICT_LABELS[decision]}
      </StatusPill>
      {decision === "approve" && payout !== null && (
        <>
          {" "}
          <span className="mono">{formatCents(payout)}</span>
        </>
      )}
    </span>
  );
}
