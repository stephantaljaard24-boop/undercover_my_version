/** Says what the signed-in handler can't do here, and why. */
export function NotAllowed({ action }: Readonly<{ action: string }>) {
  return (
    <p className="note">
      You can&apos;t {action}: that takes a handler who can sign off payouts
      over the limit. Ask one of them.
    </p>
  );
}
