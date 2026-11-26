import { startDispatch } from "./runs";
import { StartForm } from "./StartForm";

/** Start a dispatch of the queue. */
export function StartDispatch({
  onStarted,
}: Readonly<{ onStarted: () => void }>) {
  return (
    <StartForm
      title="Start a dispatch"
      action="Start dispatch"
      start={startDispatch}
      onStarted={onStarted}
    />
  );
}
