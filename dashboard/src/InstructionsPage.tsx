import { fetchInstructions } from "./api";
import { LoadState } from "./LoadState";
import { PageHeader } from "./PageHeader";
import { usePolling } from "./usePolling";

function loadOnce(): null {
  return null;
}

export function InstructionsPage() {
  const { data: instructions, problem } = usePolling(
    fetchInstructions,
    loadOnce,
  );

  return (
    <>
      <PageHeader
        title="Agent instructions"
        purpose="What the UnderCover Agent is told when it works a claim. Read only."
      />
      {instructions === null ? (
        <LoadState what="the instructions" problem={problem} />
      ) : (
        <>
          <h2>Working a claim</h2>
          <pre className="panel instructions">{instructions}</pre>
        </>
      )}
    </>
  );
}
