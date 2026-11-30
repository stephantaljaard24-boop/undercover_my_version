function capitalized(words: string): string {
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/**
 * What a page shows before it has anything: that it is loading, or why it
 * could not and what happens next.
 */
export function LoadState({
  what,
  problem,
}: Readonly<{ what: string; problem: string | null }>) {
  if (problem === null)
    return (
      <p className="panel card muted" role="status">
        Loading {what}.
      </p>
    );
  return (
    <div className="panel card failed" role="alert">
      <p className="failed-title">{capitalized(what)} could not be loaded.</p>
      <p className="muted">{problem}</p>
      <p className="muted">
        This page tries again every few seconds. Check that the backend is
        running.
      </p>
    </div>
  );
}

/** What stands where a list has nothing yet, saying what would fill it. */
export function Empty({ children }: Readonly<{ children: string }>) {
  return <p className="panel card muted">{children}</p>;
}
