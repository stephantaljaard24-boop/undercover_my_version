/** A claim's id, linked to its page. */
export function ClaimLink({ claimId }: Readonly<{ claimId: string }>) {
  return (
    <a className="mono" href={`#/claims/${claimId}`}>
      {claimId}
    </a>
  );
}
