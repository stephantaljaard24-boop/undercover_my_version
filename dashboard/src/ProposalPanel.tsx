import { useState } from "react";
import { ConfirmDialog } from "./ConfirmDialog";
import { DiffView } from "./DiffView";
import { useMe } from "./me";
import { NotAllowed } from "./NotAllowed";
import { approveProposal, rejectProposal } from "./rounds";
import type { Proposal } from "./rounds";
import { useAction } from "./useAction";

type Asking = "approve" | "reject" | null;

interface Decision {
  roundId: string;
  proposal: Proposal;
  onDone: () => void;
  onCancel: () => void;
}

function Approval({ roundId, proposal, onDone, onCancel }: Readonly<Decision>) {
  const { busy, problem, run } = useAction();
  const change = proposal.kind === "change";
  return (
    <ConfirmDialog
      title={change ? "Approve this change?" : "Approve this recipe?"}
      action="Approve"
      busy={busy}
      problem={problem}
      onCancel={onCancel}
      onConfirm={() => {
        run(() => approveProposal(roundId, proposal.number).then(onDone));
      }}
    >
      <p>
        {change
          ? "It is saved as a new version and evaluated three times. It becomes current only if the rule keeps it."
          : "It is saved as the recipe the rounds after this one follow."}
      </p>
    </ConfirmDialog>
  );
}

function Rejection({
  roundId,
  proposal,
  onDone,
  onCancel,
}: Readonly<Decision>) {
  const [reason, setReason] = useState("");
  const { busy, problem, run } = useAction();
  return (
    <ConfirmDialog
      title="Reject this proposal?"
      action="Reject"
      danger
      busy={busy}
      problem={problem}
      ready={reason.trim() !== ""}
      onCancel={onCancel}
      onConfirm={() => {
        run(() =>
          rejectProposal(roundId, proposal.number, reason.trim()).then(onDone),
        );
      }}
    >
      <label className="stacked">
        Why? The improver is told, and may propose again.
        <textarea
          rows={4}
          value={reason}
          onChange={(event) => {
            setReason(event.target.value);
          }}
        />
      </label>
    </ConfirmDialog>
  );
}

function Compared({
  label,
  before,
  after,
}: Readonly<{ label: string; before: string | null; after: string | null }>) {
  return (
    <div className="row">
      <dt>{label}</dt>
      <dd>
        {before === after ? (
          `${String(after)} (unchanged)`
        ) : (
          <>
            {before} to <strong>{after}</strong>
          </>
        )}
      </dd>
    </div>
  );
}

/** The proposal a round waits on: what it changes, why, and the decision. */
export function ProposalPanel({
  roundId,
  proposal,
  onDecided,
}: Readonly<{ roundId: string; proposal: Proposal; onDecided: () => void }>) {
  const me = useMe();
  const [asking, setAsking] = useState<Asking>(null);
  const change = proposal.kind === "change";
  const decision: Decision = {
    roundId,
    proposal,
    onDone: () => {
      setAsking(null);
      onDecided();
    },
    onCancel: () => {
      setAsking(null);
    },
  };
  return (
    <section className="panel card" aria-label="Waiting for approval">
      <h2>
        {change
          ? "A change waits for approval"
          : "A new recipe waits for approval"}
      </h2>
      <p>{proposal.reason}</p>
      {change && (
        <dl>
          <Compared
            label="Model"
            before={proposal.model_before}
            after={proposal.model}
          />
          <Compared
            label="Reasoning effort"
            before={proposal.effort_before}
            after={proposal.effort}
          />
        </dl>
      )}
      <h3>{change ? "Instructions" : "Recipe"}</h3>
      <DiffView
        lines={proposal.lines}
        label={change ? "Changes to the instructions" : "Changes to the recipe"}
      />
      {me.can_approve_over_limit ? (
        <div className="round-actions">
          <button
            type="button"
            className="button"
            onClick={() => {
              setAsking("approve");
            }}
          >
            Approve
          </button>
          <button
            type="button"
            className="button quiet"
            onClick={() => {
              setAsking("reject");
            }}
          >
            Reject
          </button>
        </div>
      ) : (
        <NotAllowed action="approve or reject the improver's proposals" />
      )}
      {asking === "approve" && <Approval {...decision} />}
      {asking === "reject" && <Rejection {...decision} />}
    </section>
  );
}
