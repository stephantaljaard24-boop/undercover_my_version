import { signOff } from "./api";
import { useMe } from "./me";
import { NotAllowed } from "./NotAllowed";
import { useAction } from "./useAction";

/** Lets the signed-in handler sign off a payout that is waiting for one. */
export function SignOffPanel({
  claimId,
  onSignedOff,
}: Readonly<{ claimId: string; onSignedOff: () => void }>) {
  const me = useMe();
  const { busy, problem, run } = useAction();

  if (!me.can_approve_over_limit)
    return <NotAllowed action="sign off this payout" />;

  return (
    <div className="sign-off">
      <button
        type="button"
        className="button"
        disabled={busy}
        onClick={() => {
          run(() => signOff(claimId).then(onSignedOff));
        }}
      >
        Sign off
      </button>
      <span className="muted small">Recorded as {me.name}</span>
      {problem && (
        <p className="small error" role="alert">
          {problem}
        </p>
      )}
    </div>
  );
}
