import { useMe } from "./me";

/** Says what the signed-in handler can't do here, and why. */
export function NotAllowed({ action }: Readonly<{ action: string }>) {
  const me = useMe();
  return (
    <p className="note">
      {me.name} can&apos;t {action}: that takes a handler who can sign off
      payouts over the limit.
    </p>
  );
}
